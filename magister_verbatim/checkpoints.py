"""Atomic, checksummed, recoverable checkpoints. No executable serialization."""
import copy,dataclasses,hashlib,json
from pathlib import Path
from .core import AppError,read_json,write_json,signature,atomic_bytes

class Checkpoint:
    def __init__(self,path,fingerprint):
        self.path=Path(path);self.previous=self.path.with_suffix('.previous.json');self.fingerprint=fingerprint
    def load(self):
        found=False
        for path in (self.path,self.previous):
            if not path.exists():continue
            found=True
            try:
                value=read_json(path);payload=value['payload']
                if value['sha256']!=signature(payload):continue
                if payload['fingerprint']!=self.fingerprint:raise AppError('STALE')
                return payload['value']
            except (OSError,ValueError,KeyError,TypeError):continue
        if found:raise AppError('STATE')
        return None
    def save(self,value):
        payload=dict(fingerprint=self.fingerprint,value=value)
        if self.path.exists():
            try:
                raw=self.path.read_bytes()
                old=json.loads(raw.decode('utf-8'))
                if old['sha256']==signature(old['payload']):atomic_bytes(self.previous,raw)
            except (ValueError,KeyError,TypeError):pass
        write_json(self.path,dict(payload=payload,sha256=signature(payload)))

class WhisperJournal:
    """Commit only complete original decoder iterations, before VAD time mapping."""
    def __init__(self,path,cancelled):
        self.path=Path(path);self.cancelled=cancelled;self.pending=[];self.store=None
        self.blocks=0;self.token_count=0

    def block(self,index):
        return Checkpoint(self.path.with_suffix('.blocks')/f'{index:08d}.json',
                          signature([self.store.fingerprint,index]))

    def restore(self,features,options,tokenizer):
        from .asr_backends import diagnostic_value
        fingerprint=signature(dict(engine='faster-whisper-1.2.1',options=diagnostic_value(options),
            features=hashlib.sha256(features.tobytes()).hexdigest(),shape=list(features.shape),
            tokenizer=list(tokenizer.sot_sequence)))
        self.store=Checkpoint(self.path,fingerprint);saved=self.store.load()
        if saved is None:return None
        state=saved.get('state')
        if not isinstance(state,dict):raise AppError('STATE')
        if 'segments' in saved:
            if not isinstance(saved['segments'],list):raise AppError('STATE')
            self.pending=copy.deepcopy(saved['segments'])
            return saved
        count=saved.get('blocks')
        if type(count) is not int or count<0:raise AppError('STATE')
        segments=[];tokens=[]
        for index in range(count):
            block=self.block(index).load()
            if not isinstance(block,dict) or not isinstance(block.get('segments'),list) or not isinstance(block.get('tokens'),list):
                raise AppError('STATE')
            segments.extend(block['segments']);tokens.extend(block['tokens'])
        self.blocks=count;self.token_count=len(tokens)
        return dict(state=dict(state,all_tokens=tokens),segments=segments)

    def remember(self,segment):
        self.pending.append(dataclasses.asdict(segment));return segment

    def commit(self,state):
        state=dict(state);tokens=state.pop('all_tokens')
        if len(tokens)<self.token_count:raise AppError('STATE')
        count=self.blocks
        if self.pending or len(tokens)>self.token_count:
            self.block(count).save(dict(segments=self.pending,tokens=tokens[self.token_count:]))
            count+=1
        # Publish the pointer only after its new block is durable. An incomplete
        # extra block is ignored and replaced by the next valid decoder commit.
        self.store.save(dict(state=state,blocks=count))
        self.blocks=count;self.token_count=len(tokens);self.pending.clear()
        if self.cancelled():raise AppError('CANCELLED')

class WindowJournal:
    def __init__(self,path,fingerprint,cancelled):
        self.directory=Path(path).with_suffix('.windows')
        self.fingerprint=fingerprint;self.cancelled=cancelled
        self.legacy=Checkpoint(path,fingerprint).load() or {}

    def window(self,key):
        digest=signature(key)
        return Checkpoint(self.directory/(digest+'.json'),signature([self.fingerprint,digest]))

    def get(self,key):
        if self.cancelled():raise AppError('CANCELLED')
        saved=self.window(key).load()
        return saved if saved is not None else copy.deepcopy(self.legacy.get(key))

    def put(self,key,value):
        self.window(key).save(value)
