# Khmer Voice Library on Apple Silicon

## Copy this prompt into Codex

```text
Set up the Khmer Voice Library from https://github.com/dev-vichea/speechlab-khmer on my Apple Silicon Mac. Read SETUP.md first. Check GitHub access, free disk space, Node.js, uv, FFmpeg and port 8880. Use a native ARM64 terminal. Clone into ~/SpeechLab if it is unused. If SpeechLab already exists, inspect it first and preserve all settings, custom voices and uncommitted work. Do not start a second copy.

For a fresh installation, follow setup/mac.sh to install only the Khmer TTS dependencies, download VoxCPM2, build the UI and install the six starter profiles. Start the server on 127.0.0.1:8880 and wait for the model to load. Verify all six previews and generate a fresh WAV in Dara's voice using “សួស្តី! សូមស្វាគមន៍មកកាន់ភ្នំពេញ។” Check that it contains audible speech and report the output path, duration, generation time and memory usage. Give me the start, status and stop commands. Keep other apps running, keep recordings local, and skip training and animation integration. If a step fails, report the exact error and what remains unverified.
```

## Manual setup for a new installation

You need read access to the private repository. Use an authenticated GitHub CLI account. With Homebrew installed, install any missing tools using `brew install gh uv node ffmpeg`. Run `gh auth login` if needed. The model alone takes about 5 GB, plus space for both Python environments and the frontend.

```sh
gh repo clone dev-vichea/speechlab-khmer ~/SpeechLab
cd ~/SpeechLab
./setup/mac.sh
./speechlab start
./speechlab status
```

The installer uses Python 3.12 through uv. It installs a separate VoxCPM2 environment, builds the frontend and downloads [VoxCPM2](https://huggingface.co/openbmb/VoxCPM2) at a fixed revision. Run it in a fresh checkout. Rerunning the installer can update packages and rebuild the frontend. To restore only missing starter profiles, use `backend/venv/bin/python setup/prepare_mac.py`. This preserves existing profile folders and the local launch configuration.

Open [SpeechLab](http://127.0.0.1:8880/) and choose **Text-to-Voice → Khmer Voice Library**. Wait for `"model_loaded":true` before generating. Play a preview or choose a name, paste Khmer text and select **Generate narration**. Download the result with **WAV**. To add a voice, select **Design voice** or import a recording you have permission to clone. A leading direction such as `(warm, playful delivery)` can guide the reading. Set extra pause to zero to apply it across the entire passage.

The six synthetic voices are Sophea, Dara, Vannak, Bopha, Malis and Rithy. They cover storytelling, energetic narration, documentary, comedy, educational and conversational speech respectively. The [Cambodian casting demos](https://www.voiceover-cambodia.com/khmer-voice-samples/) and [Ing Muyleang’s Sota preview](https://huggingface.co/datasets/muyleanging/Sota-ASR-Khmer-Data-Preview) were used for style research only. The starter archive contains original synthetic references and matching comparisons.

## Daily commands

```sh
~/SpeechLab/speechlab start
~/SpeechLab/speechlab status
~/SpeechLab/speechlab stop
```

This launcher uses one local MPS worker, experimental bfloat16 precision and offline model loading. On 16 GB machines a new take can take several minutes under memory pressure. Start with a short sentence and check pronunciation by ear. Closing the browser leaves the model loaded. Use the stop command to free memory. Check `khmer-tests/server.log` for startup failures. Keep the checkout in its original location because the generated launch configuration uses absolute paths.

Back up `backend/uploads/khmer-library/` separately. Custom voices, cached speech, downloaded models, logs and machine-specific settings stay out of Git.
