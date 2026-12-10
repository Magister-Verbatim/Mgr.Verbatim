# Magister Verbatim 0.7.2

*on the record, off the cloud*

[Dokumentacja po polsku](README.md)

**Offline transcription software for qualitative research interviews**

- **Author:** Piotr Lewulis, Department of Criminalistics, Faculty of Law and Administration, University of Warsaw
- **Operating system:** Windows 10/11 (x64) · macOS 14 or later (Apple Silicon)
- **Interface language:** Polish
- **Original code license:** MIT

Windows and macOS share the same model catalogue and workflow. Choose the package for your operating system. [Requirements](#2-hardware-requirements-and-disk-space) · [Installation](#3-installing-and-reinstalling-the-software) · [Release notes](RELEASE_NOTES.md) · [Feedback](#14-feedback)

## 1. ABOUT THE SOFTWARE

Magister Verbatim was developed for qualitative researchers who need a free, locally running tool for transcribing individual in-depth interviews (IDIs) and then reviewing and editing the transcripts themselves.

The software converts recordings to text using automatic speech recognition (ASR) models. It can also distinguish between speakers (diarisation) and suggest edits using large language models (LLMs). In “Kontrola” (Review), you can listen to individual segments, correct the transcript and then export an editable DOCX document.

You do not need to use all these features. You can limit your workflow to automatic transcription, manual text correction and document export, without installing models for text editing or automatic speaker differentiation.

Magister Verbatim runs its models locally on your computer. Once you have installed the software and downloaded your selected models, transcription, review and editing work offline. The software does not send recordings or interview content to external providers during those steps. Providers can receive connection and authentication data during downloads. [Privacy and model terms of use](#11-privacy-and-model-terms-of-use)

Transcription quality depends on the recording and the ASR model. A larger model uses more memory and may recognise speech better, depending on the recording. Models may misrecognise words, omit passages, mix up speakers or suggest edits that change the meaning of an utterance. Always compare the transcript with the recording before using it in your research. [Choosing models](#4-models-and-software-configuration)

The software is designed primarily for two-person interviews in Polish. Automatic diarisation distinguishes two speakers. English transcription is available experimentally with Whisper models. The interface and automatic text editing are designed for Polish.

Keep separate copies of original recordings and important outputs.

If you use Magister Verbatim in your research, cite the version you used. [Suggested citation](#suggested-citation-format-for-version-072)

## 2. HARDWARE REQUIREMENTS AND DISK SPACE

| Requirement | Windows x64 | macOS arm64 |
| --- | --- | --- |
| Operating system and processor | Windows 10 or 11, x64 processor with AVX2 | macOS 14 Sonoma or later, Apple Silicon (M1 or later) |
| Getting started | 16 GB of RAM is recommended. With 8 GB, you can try Whisper tiny on the CPU with editing and diarisation disabled, if enough memory is available | With 8 GB of memory, you can try Whisper tiny on the CPU with editing and diarisation disabled, if enough memory is available |
| Acceleration | The CPU is sufficient for basic use. NVIDIA CUDA can accelerate speech recognition and LLM editing | Speech recognition and diarisation run on the CPU. Apple Metal can accelerate LLM editing |
| Disk space for the application | Allow about 40 GB during installation. The first download is about 4 GB, depending on the mode. The application itself takes up several GB after cleanup | Allow room for the DMG, downloads, temporary files and the app installed in `~/Applications` |

Choose your models in “Modele…” (Models…) after installation. Larger models need more memory. At least 32 GB of RAM is recommended for more demanding Windows configurations. The full GPU profile with LLM editing requires an NVIDIA driver that supports CUDA 13.4. Around 16 GB of VRAM or more is recommended for larger models. On a Mac, the CPU and GPU share memory, so the Metal profile's requirements depend on the model and the available memory.

Allow extra space for models, recordings, results and exports. Whisper tiny is about 78 MB, and larger models can take several gigabytes or more than 10 GB. Models displays download sizes and estimated requirements.

## 3. INSTALLING AND REINSTALLING THE SOFTWARE

Version 0.7.2 is a pre-release for testing. GitHub Actions builds the Windows and macOS installers. Approved files are published in the repository's Releases section. You can work offline after installing the application and preparing the models.

**The 0.7.2 installers are not signed with a publisher certificate.** The macOS installer and app have ad hoc signatures and have not been notarised by Apple. Windows may show a reputation warning for the file or publisher, and macOS may display a developer verification warning. Download files from a trusted source and compare their SHA-256 checksums with those from the same release or test package.

### Windows x64 — EXE installer

The online installer requires Internet access and administrator privileges.

1. Download `Magister-Verbatim-0.7.2-Setup-x64.exe` and `SHA256SUMS.txt` from the same test package or the same published release in GitHub Releases.

2. Check that the downloaded installer matches the checksum provided in SHA256SUMS.txt. To do so, open PowerShell in the folder containing the downloaded installer and run the following command:

   ```powershell
   Get-FileHash -Algorithm SHA256 -LiteralPath .\Magister-Verbatim-0.7.2-Setup-x64.exe
   ```

   Compare the resulting value with the checksum assigned to the EXE file in SHA256SUMS.txt. If the values differ, do not run the installer.

3. Your browser may flag the file as an uncommon download. When you open the EXE, Microsoft Defender SmartScreen may show “Windows protected your PC”. If the file came from a trusted source and the SHA-256 checksum matches, select **More info**, check the installer name, then select **Run anyway**. The publisher may appear as “Unknown publisher”. If Windows reports a detected threat or blocks the installer without this option, stop. On a managed computer, contact your administrator. [Microsoft's SmartScreen documentation](https://learn.microsoft.com/windows/apps/package-and-deploy/smartscreen-reputation)

   You can read the MIT License and component notices or save them with “Zapisz wykaz i teksty licencji…” (Save list and license texts…). Accept the terms and click “Pobierz i zainstaluj…” (Download and install…). Choose the folder and compute mode before starting the installation. CPU only skips CUDA downloads. GPU mode reports the failing download and stops installation. Automatic mode reports the CUDA error and continues with a CPU installation. On a standard Windows setup, the default folder is `C:\Program Files\MagisterVerbatim`.

4. The installer will download the required libraries in specified versions from their providers' distribution channels, verify the checksums, and prepare the software on your computer. When the installer starts Windows Installer (MSI), User Account Control may ask whether to allow changes to your device. If you started the installation, select **Yes** or enter administrator credentials when prompted. If the required Microsoft Visual C++ Runtime libraries are missing from your computer, the original Microsoft installer may also be launched.

5. Once installation is complete, select “Uruchom Magister Verbatim” (Launch Magister Verbatim) or “Otwórz instrukcję” (Open instructions). You can return to these instructions later using the “README i instrukcja” (README and instructions) shortcut in the Start menu. If the installer prompts you to restart the system, restart your computer.

If you do not grant permission to perform actions requiring administrator privileges, you can launch the installer again and retry the installation. Previously downloaded files may be reused if they pass the integrity check.

### Updating or reinstalling on Windows

Close Magister Verbatim and back up important projects. Run the 0.7.2 installer and confirm the registered installation folder. The reinstall preserves your projects and models. You can check the models again in “Modele…” (Models…). Open saved results with “Otwórz zapisany wynik…” (Open saved result…). When a saved queue cannot resume, Magister Verbatim can offer a new attempt with the same recordings.

### macOS arm64 — online installer in a DMG

1. Download `Magister-Verbatim-0.7.2-macOS-arm64-Setup.dmg` and `SHA256SUMS-macOS.txt` from the same test artifact or published release.
2. In Terminal, run `shasum -a 256 Magister-Verbatim-0.7.2-macOS-arm64-Setup.dmg` and compare the result with the DMG entry in the checksum file. If it matches, open the DMG and run **Install Magister Verbatim**. Installation requires an internet connection.
3. The first time you open **Install Magister Verbatim**, macOS may say that Apple cannot check the installer for malicious software or verify the developer. If you trust the download and the checksum matches, dismiss the alert with **Done** (or **OK**). Open **Apple menu → System Settings → Privacy & Security**. Under **Security**, find the installer, select **Open Anyway**, then confirm with **Open**.
4. The installer places the app in `~/Applications`. Open it and prepare your models under “Modele…”. To update, quit the app and run the installer. Your data and models are stored separately.

The installer and app have ad hoc signatures and have not been notarized by Apple. If you see the same warning the first time you open **MagisterVerbatim.app**, repeat these steps for the app. [macOS guide (Polish)](docs/MACOS.md#pobranie-i-instalacja)

The installer downloads FFmpeg and ffprobe from Jellyfin's FFmpeg release and playback libraries from PyPI. The same procedure applies to test packages and public releases. [macOS guide (Polish)](docs/MACOS.md)

## 4. MODELS AND SOFTWARE CONFIGURATION

Magister Verbatim uses several types of models. Each is responsible for a different stage of interview processing. Before the first transcription, at least one speech recognition model must be prepared. The other features are optional.

### ASR (Automatic Speech Recognition) model – speech recognition

Converts audio from a recording into text. Available models include the Whisper family and Wav2Vec2 PL. Smaller models take up less disk space, have lower hardware requirements and allow you to get started more quickly. Larger models may provide different recognition quality at the cost of increased memory requirements and processing time. The result also depends on the characteristics of the recording. The “Pokaż więcej modeli rozpoznawania mowy” (Show more speech recognition models) option displays additional models. The Wav2Vec2 PL model is intended for recognising Polish speech and does not add punctuation to the text.

### LLM (Large Language Model) – large language model

Used for automatically editing text obtained from the ASR model. Depending on the selected editing variant, it may, for example, correct punctuation, improve the presentation of utterances or remove unnecessary filler words. The LLM receives the transcript text rather than the audio recording, so it cannot independently verify whether its changes correspond to what the speaker actually said.

You can choose from Bielik and Mistral models. Installing an LLM is optional. Selecting “Bez instalacji LLM” (Do not install an LLM) still allows you to use automatic transcription, audio playback, manual correction and document export. If an LLM is already installed, you can also choose not to use it for a particular task by disabling LLM editing. The editing feature is intended for text in Polish.

### Speaker differentiation model (speaker diarisation)

The “Pobierz Community-1 do rozpoznawania mówców” (Download Community-1 for speaker diarisation) option allows you to prepare a model that helps determine when one speaker is talking and when the other is talking in the recording. The model does not establish the identity of these individuals. To download the model, you must have a Hugging Face account, accept the model's access terms, and enter a token with read permissions in the wizard to enable the download. The token is needed to download the files. You can open the access terms using the “Warunki modelu” (Model terms) button. If you do not need this feature, you can skip it.

### Preparing the models

1. Open “Modele…” (Models…) and select the compute profile. On Windows, choose “Procesor i pamięć RAM” (CPU and RAM) or “Karta graficzna (CUDA…)” (GPU). On Mac, choose “Procesor (Apple Silicon)” (CPU) or “Apple Metal (redakcja LLM)” (LLM editing).
2. Select an ASR model and decide whether you need automatic speaker differentiation. The wizard selects “Bez instalacji LLM” (Do not install an LLM) on first setup. To use LLM editing, choose a model in the wizard and enable “Redaguj tekst modelem językowym (LLM)” in Transcription.
3. Check available disk space. Use “Wybierz…” (Select…) next to the model folder if you want to store the model files elsewhere.
4. Click “Przygotuj i sprawdź modele” (Prepare and check models). The wizard will download missing files, verify their integrity and attempt to run the selected set of models. Internet access is required for this step if the necessary files have not already been downloaded.
5. After the check has completed successfully, you can start working offline. Model readiness applies to the selected configuration and computing profile. Before starting work with a different configuration, check its readiness.

If you interrupt model preparation using the “Anuluj” (Cancel) button, verified files downloaded up to that point will be retained.

The “Licencje i źródła modeli” (Model licenses and sources) button opens information about the terms of use and authors of the models. Pay particular attention to this information if you work with interview recordings containing personal data. The terms of some language models restrict the processing of such data even on the user's own computer. Further information can be found in Section 11 and in THIRD_PARTY.md and docs/DEPENDENCIES.md.

## 5. YOUR FIRST TRANSCRIPTION IN FIVE STEPS

Open a project before using Transcription. To enter Control, open a result from Transcription or Projects. You can also open a saved result directly. Export can save Word documents from an open result with full, partial or no listening confirmation. Project diagnostics are also available after a failed transcription.

Whisper tiny and base are quick ways to try the application, but may omit or change negations, numbers and proper names. Choose a model for your interviews based on available memory and processing time. If your hardware allows, compare a larger model using a short sample with a reference transcript. Listen to every passage you intend to quote.

1. Open “Modele…” (Models…). Select the CPU profile, check “Pokaż więcej modeli rozpoznawania mowy” (Show more speech recognition models), and select Whisper tiny. Select “Bez instalacji LLM” (Do not install an LLM) and uncheck “Pobierz Community-1 do rozpoznawania mówców” (Download Community-1 for speaker diarisation).

2. Click “Przygotuj i sprawdź modele” (Prepare and check models). Wait for the wizard to download the required files and finish checking the configuration. Once the models have been checked successfully, you can perform transcription without Internet access.

3. In Projects, click “Nowy projekt…” (New project…), name the project and save it. Select “Przejdź do transkrypcji” (Go to transcription), add one or more recordings, check the language and audio mode, then click “Transkrybuj oczekujące nagrania” (Transcribe pending recordings).

4. Select a completed recording and click “Otwórz w Kontroli” (Open in Review). After an error, select the recording to see its cause, correct the settings and click “Ponów transkrypcję” (Retry transcription).

5. Once you have finished working on the text, click “Przejdź do Eksportu” (Go to export for this transcript), then “Zapisz dokument Word…” (Save DOCX…). Open the saved document and check its content, speaker labels and information about which segments have been verified against the recording.

## 6. TRANSCRIPTION AND THE RECORDING QUEUE

Magister Verbatim supports local WAV, MP3, M4A and MP4 files. For a video it uses the audio track. If a file has several tracks, pick the one you want when adding it, or select the recording later and click “Zmień ścieżkę…” (Change audio track…).

Save a named project before adding recordings. Transcription shows its name above the list. You can return to the project and process its recordings in sequence. “Usuń z listy” (Remove from list) removes a recording from the transcription list. The source file and saved attempts remain available.

### Transcription settings

- Choose the compute profile for the new task in Transcription. Windows shows “Procesor (CPU)” and “GPU (CUDA)”. Mac shows “Procesor (Apple Silicon)” and “Apple Metal (redakcja LLM)”. Click “Sprawdź ponownie” (Check again) to refresh the model readiness status for the selected profile.

- “Folder wyników” (Output folder) is where Magister Verbatim stores each attempt, its files and Review corrections. By default, `Magister Verbatim wyniki` is stored in the `Documents` folder in your home directory.

- “Redaguj tekst modelem językowym (LLM)” (Transcription with LLM editing) – when enabled, the software first recognises speech using an ASR model and then passes the resulting text to the prepared language model for editing. If the option is disabled, the result is the text recognised by the ASR model, which you can review and correct yourself. The LLM editing feature is intended for Polish.

- “Warianty redakcji” (Editing variants) – allows you to prepare several edited versions of the same text obtained from ASR. The “Konserwatywny” (Conservative) variant emphasises preserving the content of utterances, correcting punctuation and improving the presentation of the text. The “Bardziej czytelny” (More readable) variant allows, among other things, the removal of some filler words. The “Jeszcze bardziej wygładzony” (Further polished) variant allows the model to perform further cautious editing. Each variant may contain errors or unwanted changes and must therefore be checked against the source recording.

- In “Język nagrania” (Recording language), choose “Polski” (Polish) or “Angielski (tryb eksperymentalny)” (English, experimental). Use Whisper for English. Automatic editing is available for Polish.

- “Nazwa pierwszego mówcy” (First speaker name) and “Nazwa drugiego mówcy” (Second speaker name) are in Additional settings. The names follow the order in which each recognised speaker first appears. You can change them in Control after transcription. Speaker diarisation assigns utterances within a recording without identifying people.

- “Tryb dźwięku” (Audio mode) controls the channels used from the selected audio track. “Wspólny miks” (Combined mix) mixes channels. “Lewy (kanał 1)” and “Prawy (kanał 2)” select the left or right channel. Use “Osobne mikrofony stereo” (Separate stereo microphones) when two speakers are recorded on separate channels of a stereo file.

- “Ogranicz powtórzenia między kanałami” (Reduce duplicates across channels) is in Additional settings for separate stereo microphones. It helps when both microphones picked up the same voice. If one speaker is very quiet, compare the output with the setting enabled and disabled.

- “Słownik terminów (TXT)” (Glossary) in Additional settings gives Whisper hints for words such as names. Save one term per line in a UTF-8 text file of up to 20,000 characters. Check the spelling in the resulting transcript.

### Starting, pausing and retrying transcription

- “Transkrybuj oczekujące nagrania” (Transcribe pending recordings) starts processing successive recordings.
- “Wstrzymaj transkrypcję” (Pause transcription) stops processing when the software reaches the next point at which it can safely save its current state. Stopping may not occur immediately.
- “Wznów transkrypcję” (Resume transcription) allows you to continue a task using previously saved results, provided that the recording, settings and software build match.
- “Anuluj transkrypcję” (Cancel transcription) interrupts further processing. Partial results saved up to that point remain available in the projects.

If an attempt fails, select the recording and read the message below the list. Correct the settings and click “Ponów transkrypcję” (Retry transcription). You can also retry a completed recording with a different model or settings. Each retry is saved as a new attempt for the same recording.

## 7. PROJECTS AND PREVIOUS TRANSCRIPTS

“Nowy projekt…” (New project…) saves a named project. Open it with “Przejdź do transkrypcji” (Go to transcription). Expand it in Projects to see saved attempts. The actions below apply to selected results. Use Ctrl+N or Ctrl+O on Windows, and ⌘N or ⌘O on macOS.

To rename a project, select one project and click “Zmień nazwę projektu…” (Rename project…). Use a valid folder name. Names that differ only by letter case are treated as the same name. The action renames the entire project folder in the application data directory. Recordings and transcription attempts remain available at their existing locations. Older projects get their own folder when you first rename them.

Use “Wyświetl instrukcję” (Show instructions) next to “Modele…” (Models…) and “Zamknij” (Close) to open this guide from any tab.

The following features are available in the “Projekty” (Projects) tab:

- “Otwórz zapisany wynik…” (Open saved result…) loads the folder of one attempt containing `manifest.json`. To move a result to another drive or computer, copy the entire attempt folder and keep the original recording accessible.

- “Otwórz w Kontroli” (Open review) – opens the selected transcript for playback and manual correction. You can achieve the same result by double-clicking an entry in the project list.

- “Wznów przetwarzanie” (Resume processing) – allows you to check whether work can be continued on a project whose processing was interrupted, taking into account the state of its queue.

- “Otwórz folder wyników” (Project folder) opens the project folder in File Explorer on Windows or Finder on macOS.


- “Usuń tylko wpis z listy” (Hide result from the list) hides a selected result. Use “Otwórz zapisany wynik…” (Open saved result…) to show it again.

- “Przenieś foldery projektów do Kosza…” (Move project folders to Trash…) moves the folders of selected results, including their corrections. Use Shift or Ctrl on Windows, or Shift or ⌘ on macOS, to select multiple results. Check the folders before confirming.

## 8. REVIEWING AND CORRECTING THE TRANSCRIPT AGAINST THE RECORDING

Review is used to compare automatically recognised or edited text with the content of the recording. It enables you to correct the transcript yourself, evaluate suggestions made by the language model, and record which segments have actually been checked by the user.

1. In the “Wariant” (Variant) field, select the version of the transcript you want to review. In the segment list, you can search for text and navigate to specific points in the recording. The “Bez potwierdzenia odsłuchu” (Without listening confirmation) filter helps locate segments that have not yet been marked as checked. The “Z ostrzeżeniami lub sugestiami” (With warnings or suggestions) filter helps identify places where the software indicates uncertainty or suggests changes. The absence of a warning does not mean that the transcript is necessarily correct.

2. Listen to the selected segment using the “Odtwórz lub wstrzymaj” (Play / pause), “−5 s” or “Powtarzaj fragment” (Loop segment) buttons. You can select the available audio source, playback device and the value in “Prędkość odtwarzania” (Playback speed), from 0.5× to 2×. Timing information and the speaker label help you locate the relevant segment. If the source recording is unavailable or has been changed, pay attention to the message displayed during playback and to information about previous listening confirmations.

3. Make your own changes in the transcript editor. When “Pokaż zmiany” (Show changes) is enabled, the software displays suggested deletions in red, insertions in green and changes made by the user in blue. You can still edit the text yourself. The “Przywróć tekst automatyczny” (Restore automatic text) button restores the automatically generated text of the current segment. The “Cofnij zmianę” (Undo change) and “Ponów zmianę” (Redo change) functions are also available using the keyboard.

4. To review editing suggestions, use the “Następna sugestia” (Next suggestion) button, which allows you to navigate between successive suggested changes within the current utterance. The “Odrzuć sugestię” (Reject suggestion) button records the decision to reject it. The “Zastosuj sugestię…” (Apply suggestion…) option allows you to apply a selected suggestion after checking the passage to which it relates. If your own correction and a model suggestion concern the same passage, the user's changes take precedence.

5. If you do not want to include a particular segment in the document exported after review, select “Pomiń w eksporcie” (Omit from export). This does not delete its original content or correction history from the project. The segment can be included again using the “Uwzględnij w eksporcie” (Include in export) button. If, rather than excluding a segment, you retain it in the transcript but delete all its content in the editor, the DOCX document will indicate that the text was removed during review.

6. After checking a segment, select “Potwierdź odsłuch i przejdź dalej” (Confirm and continue) or “Potwierdź odsłuch” (Confirm listening). The software will record your declaration that the content of that segment has been compared with the recording. Confirmation is not an automatic assessment of text accuracy by the software. If you subsequently change the text of a confirmed segment, it must be checked against the recording and confirmed again. The “Cofnij potwierdzenie odsłuchu” (Revoke listening confirmation) button allows you to withdraw a previous declaration. The save status is displayed in the editor.

For a short fragment, Review highlights the selected words in the surrounding ASR text. You can play the whole sentence or the available context. “Możliwe zapętlenie ASR” (Possible ASR loop) flags repeated text for you to check against the recording. You decide whether to edit it.

Use “Ustawienia kontroli…” (Review settings…) to change how segments are grouped, show the text before editing, or record an assessment of the selected suggestion. The “Prywatne uwagi” (Private notes) field saves notes in the project.

For an unidentified speaker, click “Przypisz mówcę…” (Assign speaker…). Choose a person from the list or enter a new name. The assignment applies to this utterance in the current transcript variant and appears in the Word export. You can change the assignment or restore the original label.

To rename or swap the two speakers throughout the open recording result, select “Zmień nazwy rozmówców…” (Rename speakers…). The app saves the labels and generates a new copy of the automatic outputs. Earlier Word exports keep the labels they had when saved.

## 9. EXPORTING RESULTS AND SHARING TRANSCRIPTS

Magister Verbatim allows you to save both the final text after manual correction and the results of automatic processing, as well as additional files documenting the transcription workflow.

### “Zapisz dokument Word…” (Save DOCX…) in the “Dokument po kontroli” (Reviewed document) panel

Creates a Word document containing the current version of the text after the user's corrections and information about the extent of confirmed listening. Successive segments by the same speaker form one text block. A grey line under the speaker name shows the time range of the whole contribution and its playback verification status. For a partially verified contribution, it shows how many segments were checked.

### “Więcej opcji eksportu” (More export options) → “Odtwórz wyniki automatyczne i panel HTML…” (Regenerate automatic outputs and the HTML panel…)

Automatic processing saves DOCX, TXT and JSON files, a source audit and the `05_KONTROLA.html` panel. LLM editing also saves each edited variant and a change log, including CSV. The regenerate option makes a new set from saved outputs. Save manual corrections using “Zapisz dokument Word…” (Save Word document…) in the Reviewed document panel.

### HTML review panel

Open `05_KONTROLA.html` in a browser to edit text, save or load JSON copies of corrections, and export DOCX offline. To play fragments and confirm playback review, select a track and click “Wybierz i sprawdź plik…” (Select and verify file). The panel checks the file contents against the project recording. Previous confirmations remain in the review record as historical until verification succeeds. If the browser cannot read or verify the file, open the result in Review in Magister Verbatim. You can regenerate the HTML panel from the Export tab.

Browser draft autosave is off by default. If enabled, corrections and notes remain in the browser profile. Use “Usuń szkic z tej przeglądarki” (Delete the draft from this browser) to remove the draft and turn autosave off. Deleting the project or application data leaves browser drafts in place. For older panels, clear site data in the relevant browser profile. The 05_KONTROLA.html file contains the full recording path, interview text and project identifiers. Check these before sharing the file.

### “Więcej opcji eksportu” → “Zapisz prywatną kopię poprawek (JSON)…” (Save a private copy of corrections…)
Saves the current review state for the open transcript variant in a separate JSON file, including edits, listening confirmations, notes and decisions. Use it to back up your work before moving or restoring it. The JSON can contain interview text and private notes.

### “Więcej opcji eksportu” → “Wczytaj kopię poprawek (JSON)…” (Load a copy of corrections…)
Loads a compatible JSON copy into the currently open result and variant. The app checks compatibility before asking for confirmation. Confirming replaces the current review state. You can undo the import.

### “Eksportuj dane projektu…” (Export project data…)

In Export, select a project and save a ZIP with settings, attempts, errors and available model outputs. It may include text before and after editing, LLM prompts and responses, and assigned speaker intervals. You can save it after a failed attempt before opening any result in Review. The ZIP contains JSON files. Audio files stay outside the archive.

“Więcej opcji eksportu” (More export options) → “Zapisz raport techniczny (JSON)…” (Save technical report…) records current hardware information. For a saved result, it records the version and build of the run and of the application saving the report separately, along with stage durations and error codes when available. It omits interview text and recording paths. You can save it without an open result.

Remember that DOCX documents, the HTML panel, JSON files, logs and entire project folders may contain different information. Some of them may disclose content that was not included in the final transcript. Before sharing any file, check its contents, particularly the interview text, speaker labels, private notes and information about corrections.

## 10. DATA STORAGE, TROUBLESHOOTING AND UNINSTALLATION

### Where does the software store data?

Magister Verbatim stores settings, the project catalogue, recording lists, attempt history and downloaded models in these folders by default.

- Windows — `%LOCALAPPDATA%\MagisterVerbatim`
- macOS — `~/Library/Application Support/MagisterVerbatim`

The output folder controls where attempt files are saved. Choose the model folder separately in Models. To move a result for review on another computer, keep the whole folder of that attempt. You may need to locate the recording again after moving between platforms or drives.

### Windows installer logs

The Windows installer saves logs in

```text
%LOCALAPPDATA%\MagisterVerbatimSetup\logs
```

or in the folder for the particular installation task. You can navigate to this folder using the “Otwórz dzienniki instalatora” (Open installer logs) button in the installer.

After successful installation, the installer removes its own working files and files downloaded for that release. After a failed or interrupted installation, some files remain on disk to help identify the cause of the problem or retry installation. Previous installation tasks and archives are retained.

### What should I do if the software does not start transcribing?

If “Transkrybuj oczekujące nagrania” (Transcribe pending recordings) is disabled, make sure a project is open, at least one recording is pending, and the current operation has finished. After an error, select the recording, read the message and click “Ponów transkrypcję” (Retry transcription) after correcting the settings. For model problems, open Models and check the selected configuration.

If audio playback does not work, check whether the software still has access to the original recording and whether the correct audio device is selected in the playback settings. Additional information about troubleshooting and using logs can be found in SUPPORT.md.

### Uninstalling the software

On Windows, use “Odinstaluj” (Uninstall) in the EXE installer or the installed applications settings. Standard uninstallation removes the application. In advanced mode you can also select user data, downloaded models and project files for permanent deletion.

Before confirming advanced uninstallation, carefully review the list of files and folders to be deleted. Keep copies of important results, projects and original recordings outside the set of data selected for deletion.

On macOS, quit Magister Verbatim and move the application to Trash. The data and output folders stay on disk.

## 11. PRIVACY AND MODEL TERMS OF USE

Magister Verbatim uses your computer for transcription, review and editing. Internet access is required to install the application and download models. You can work offline once your models are ready.

On Windows, firewall rules restrict the processes that handle user data. On macOS, a system profile limits the worker process and its tools to connections within the same computer. LLM editing sends the transcript text to the local language model. [Privacy guide (Polish)](docs/PRIVACY.md)

Local data processing does not, however, mean that all models can be used without restrictions. The models and libraries used by Magister Verbatim are subject to separate licenses or terms of use established by their providers.

Some language models are subject to terms restricting the processing of personal data, even without Internet access. This applies, among others, to the SpeakLeash terms indicated in the wizard for Bielik 3 models. These models are intended for adult users, and according to the terms indicated for these models, personal data should not be processed using them.

If an interview contains personal data and the terms of the selected LLM do not permit its processing, do not pass text containing such data to that model. You can choose not to install a language model by selecting “Bez instalacji LLM” (Do not install an LLM), or disable LLM editing in the task settings if the model is already installed. You will still be able to transcribe the recording, correct the text yourself and export it.

Before selecting a model, familiarise yourself with its provider's current terms, the information displayed in the wizard and the software's licensing documentation.

Remember also to secure your local files appropriately. Recordings, projects, corrections, private notes and exports may contain sensitive information. Do not publicly share actual interviews, complete projects or model access tokens.

Further information can be found in docs/PRIVACY.md.

## 12. LICENSE, AUTHORSHIP AND CITATION

Copyright (c) 2026 Piotr Lewulis

The original Magister Verbatim code is released under the MIT License. The license permits free use, copying, modification and redistribution of the software, including for commercial purposes, provided that the copyright notice and license text are retained in copies or substantial portions of the software. Libraries, models and other components from external providers are subject to separate terms.

Magister Verbatim is provided “as is” (in its existing condition). To the extent permitted by law, the author provides no warranties and accepts no liability for damages arising from the use, operation or output of the software. Always check the resulting transcripts by comparing them with the source recordings.

If you use Magister Verbatim in your academic work, please cite the software in your publication, including the version number actually used. For research reproducibility, it is also advisable to document the ASR and LLM models used, the processing settings and how manual transcript review was carried out.

### Suggested citation format for version 0.7.2

Lewulis, P. (2026). Magister Verbatim: offline interview transcriptions (Version 0.7.2) [Computer software].

Citation metadata is available in [CITATION.cff](CITATION.cff).

The OpenAI Codex assistant was used to write and modify code, automated checks and documentation for Magister Verbatim, including version 0.7.2. The author defined the requirements, made the design decisions, checked how the application works and is responsible for the release. The [build and test instructions](BUILDING.md) describe the automated checks.

### Licensing documents

- LICENSE – the full, standard text of the MIT License in English.
- Licencja.txt – bilingual user information containing notices concerning licensing and software operation, a Polish translation of the MIT License and its original English text.
- THIRD_PARTY.md – a list of licenses and terms of use for third-party components and models.
- docs/DEPENDENCIES.md – a detailed list of dependencies, component versions, download sources and licensing information.

On Windows, license notices are available in the installation folder and from “Zapisz wykaz i teksty licencji…” (Save list and license texts…) in the EXE installer. On macOS, the application's resources contain its license and the notices for bundled tools and models. [Third-party notices](THIRD_PARTY.md)

## 13. OTHER DOCUMENTATION

The project repository also contains the following documents:

- [Changelog (Polish)](CHANGELOG.md)
- [Build on Windows (Polish)](BUILDING.md)
- [Install, build and test on macOS (Polish)](docs/MACOS.md)
- [Support (Polish)](SUPPORT.md)

The repository documentation also contains information about tests and automated code verification (CI, Continuous Integration).

## 14. FEEDBACK

Share feedback, report bugs and suggest changes in Polish or English through the repository's Issues section. If an issue already covers your feedback, add a comment. For a new issue, choose the relevant form. When reporting a bug, include the app version, operating system, expected and actual behaviour, and brief steps to reproduce it.

Issues in a public repository are visible to everyone. Use synthetic examples. Leave out real recordings, transcripts, projects, personal data, tokens and unredacted logs.

Report security vulnerabilities and other confidential matters by email to mgr.verbatim@pm.me. Use synthetic examples and leave out real recordings, transcripts and personal data.
