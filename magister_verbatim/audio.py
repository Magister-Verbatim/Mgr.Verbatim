"""Local decoder, file-only protocols, streaming conversion with PTS."""
from pathlib import Path
import contextlib,hashlib,json,math,os,shutil,subprocess
from .core import AppError,app_root,artifact,require_local,resource,sha,validate_artifact,write_json
from .platform_runtime import MACOS, subprocess_options
from .security import restricted_command

AUDIO_BLOCK_SIZE = 4 * 1024 * 1024

def decoder(name):
    if MACOS:
        p = resource(f'ffmpeg/{name}')
        if not p.is_file():
            p = app_root()/'vendor'/'ffmpeg'/name
    else:
        root=app_root();p=root/'ffmpeg'/(name+'.exe')
        if not p.is_file():p=root/'vendor/ffmpeg'/(name+'.exe')
    if not p.is_file():raise AppError('STATE')
    return str(p)

def probe_details(path):
    try:
        p=require_local(path)
        args = [decoder('ffprobe'), '-v', 'error', '-protocol_whitelist', 'file,pipe', '-show_entries',
                'stream=index,codec_type,codec_name,channels,sample_rate:format=duration', '-of', 'json', str(p)]
        r = subprocess.run(restricted_command(args), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL, timeout=60, **subprocess_options())
        if r.returncode:raise AppError('AUDIO')
        value=json.loads(r.stdout);streams=[{'index':s['index'],'codec':s['codec_name'],'channels':int(s['channels']),
            'sample_rate':int(s['sample_rate'])} for s in value.get('streams',[]) if s['codec_type']=='audio']
        duration=float(value.get('format',{}).get('duration',0))
        if not math.isfinite(duration) or duration<0:raise AppError('AUDIO')
        return streams,duration
    except subprocess.TimeoutExpired:raise AppError('AUDIO_TIMEOUT') from None
    except AppError:raise
    except Exception:raise AppError('AUDIO') from None

def probe(path):return probe_details(path)[0]

def audio_file_identity(path, expected_sha256, previous=None, *, block_hashes=None):
    file = require_local(path)
    if file != Path(path):
        raise AppError('AUDIO')

    def identity():
        info = file.stat()
        return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)

    before = identity()
    if expected_sha256 and (block_hashes is not None or tuple(previous or ()) != before):
        if block_hashes is None:
            digest = sha(file)
        else:
            full = hashlib.sha256()
            blocks = []
            with file.open('rb') as stream:
                while block := stream.read(AUDIO_BLOCK_SIZE):
                    full.update(block)
                    blocks.append(hashlib.sha256(block).hexdigest())
            digest = full.hexdigest()
        if digest != expected_sha256 or identity() != before:
            raise AppError('REVIEW_AUDIO_CHANGED')
        if block_hashes is not None:
            block_hashes.extend(blocks)
    return before

def prepare(source,out,config,recording_id,run_id,expected_hash,progress,cancelled,*,project=None):
    import numpy as np,soundfile as sf
    source=require_local(source);out=Path(out);out.mkdir(parents=True,exist_ok=True)
    before=source.stat();actual=sha(source)
    if actual!=expected_hash:raise AppError('STALE')
    streams,duration=probe_details(source);index=config.get('audio_stream')
    if not streams:raise AppError('NO_AUDIO_TRACK')
    if index is None and len(streams)!=1:raise AppError('AUDIO_TRACK')
    stream=next((s for s in streams if s['index']==index),None) if index is not None else streams[0]
    if stream is None:raise AppError('AUDIO_TRACK')
    channels=stream['channels'];channel=config.get('channel','mix')
    if channel=='separate' and channels!=2:raise AppError('STEREO_REQUIRED')
    if channel not in ('mix','separate') and int(channel)>=channels:raise AppError('AUDIO_CHANNEL')
    if shutil.disk_usage(out).free<(duration or 9000)*(160000 if channel=='separate' else 64000)+256*1024**2:raise AppError('DISK')
    tmp=out/'audio.partial.wav';final=out/'audio.wav';samples=0;peak=0.;process=None
    args=[decoder('ffmpeg'),'-hide_banner','-loglevel','error','-nostdin','-protocol_whitelist','file,pipe','-copyts',
          '-i',str(source),'-map',f"0:{stream['index']}",'-vn','-sn','-dn','-af','aresample=16000:async=1:first_pts=0',
          '-ar','16000','-acodec','pcm_f32le','-f','f32le','pipe:1']
    try:
        process = subprocess.Popen(restricted_command(args), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL, **subprocess_options())
        channel_files=[]
        with contextlib.ExitStack() as stack:
            writer=stack.enter_context(sf.SoundFile(tmp,'w',samplerate=16000,channels=1,subtype='FLOAT'))
            channel_writers=[]
            if channel=='separate':
                for number in range(2):
                    partial=out/f'channel-{number}.partial.wav';target=out/f'channel-{number}.wav'
                    channel_writers.append(stack.enter_context(sf.SoundFile(partial,'w',samplerate=16000,channels=1,subtype='FLOAT')))
                    channel_files.append((partial,target))
            while True:
                if cancelled():raise AppError('CANCELLED')
                block=process.stdout.read(32768*channels*4)
                if not block:break
                if len(block)%(channels*4):raise AppError('AUDIO')
                x=np.frombuffer(block,dtype='<f4').reshape(-1,channels)
                if not np.isfinite(x).all():raise AppError('AUDIO')
                mono=x.mean(axis=1) if channel in ('mix','separate') else x[:,int(channel)]
                for number,channel_writer in enumerate(channel_writers):channel_writer.write(x[:,number])
                if channel=='mix' and channels>1 and samples<30*16000:
                    maximum=float(np.max(np.sqrt(np.mean(x*x,axis=0))));mixed=float(np.sqrt(np.mean(mono*mono)))
                    if maximum>.01 and mixed<maximum*.08:raise AppError('CHANNELS')
                if shutil.disk_usage(out).free<len(mono)*4+32*1024**2:raise AppError('DISK')
                peak=max(peak,float(np.max(np.abs(x if channel=='separate' else mono))));writer.write(mono);samples+=len(mono)
                if duration:progress(min(.99,samples/16000/duration))
        if process.wait()!=0 or not samples:raise AppError('AUDIO')
        after=source.stat()
        if before.st_size!=after.st_size or before.st_mtime_ns!=after.st_mtime_ns:raise AppError('STALE')
        os.replace(tmp,final)
        for partial,target in channel_files:os.replace(partial,target)
        original_channels=[{'path':str(target),'sha256':sha(target),'channel':str(number)} for number,(_,target) in enumerate(channel_files)]
        asr_channels=original_channels;crosstalk={'method':'disabled'}
        if original_channels and config.get('suppress_crosstalk',True):
            from .stereo import prepare_channel_inputs
            asr_channels,crosstalk=prepare_channel_inputs(original_channels,out,cancelled)
        data={'source_path':str(source),'source_sha256':actual,'source_size':before.st_size,'duration':samples/16000,
              'channels':channels,'sample_rate':16000,'audio_stream':stream['index'],'working_audio':str(final),'working_sha256':sha(final),
              'transform':{'resample_hz':16000,'channel':channel,'preserve_presentation_timeline':True,
                           'decoder':'ffmpeg-jellyfin-8.1.3-2' if MACOS else 'ffmpeg-lgpl-8.1'},'peak':peak,
              'channel_audio':asr_channels,'original_channel_audio':original_channels,'crosstalk_processing':crosstalk}
        result=artifact('recording',recording_id,run_id,data);validate_artifact(result)
        stored=result
        if project is not None:
            from .pipeline import map_artifact_paths, project_relative
            stored=map_artifact_paths(result,lambda path:project_relative(project,path))
        write_json(out/'recording.json',stored);progress(1.);return result
    except AppError:raise
    except OSError as e:raise AppError('DISK' if getattr(e,'winerror',None)==112 or e.errno==28 else 'PERMISSION') from None
    except Exception:raise AppError('AUDIO') from None
    finally:
        if process:
            if process.poll() is None:
                process.terminate()
                try:process.wait(5)
                except subprocess.TimeoutExpired:process.kill();process.wait()
            process.stdout.close()
