# WisprFlow Lite - Python CLI Version

This is the original command-line Python voice transcription application.

## Requirements

- **Hardware**: A functioning microphone/audio input device
- **OS**: Windows, macOS, or Linux with desktop environment
- **Python**: 3.8+
- **Not compatible with**: Headless servers, containers without audio access, CI/CD environments

## Quick Start

1. **Setup Virtual Environment**:
   ```bash
   cd python-cli
   python3 -m venv venv
   source venv/bin/activate  # macOS/Linux
   ```

2. **Install Dependencies**:
   
   **Linux Users**: First install system dependencies for PyAudio:
   ```bash
   sudo apt-get update
   sudo apt-get install -y portaudio19-dev python3-dev
   ```
   
   Then install Python packages:
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure API Key**:
   ```bash
   cp .env_example .env
   # Edit .env and add your OpenAI API key
   ```

4. **Run Application**:
   
   **Standard Version (Global Hotkeys)**:
   ```bash
   python voice_transcriber.py
   ```
   
   **Terminal Version (WSL2 Compatible)**:
   ```bash
   python voice_transcriber_terminal.py
   ```
   
   **In-Memory Version (Fastest, No Temp Files)**:
   ```bash
   python voice_transcriber_memory.py
   ```

## Usage

### Standard Version
- Press and hold **Option/Alt key** to record
- Release to transcribe and type text
- Press **Ctrl+C** to quit

### Hotkey Version (Keyboard or Mouse)
- Press **F9** (or **Fn+F9** on laptops without dedicated F9 key) to start/stop recording
- **OR** Click **middle mouse button** (wheel click) to start/stop recording
- Text is automatically transcribed and typed/copied to clipboard
- Press **Ctrl+C** to quit

### Terminal Version (Recommended for WSL2)
- Press **ENTER** to start recording
- Press **ENTER** again to stop recording and transcribe
- Text is automatically typed to active window after 3-second delay
- Type `clipboard` to toggle clipboard-only mode
- Type `quit` to exit

### In-Memory Version (Fastest Performance)
- Same interface as Terminal Version
- **No temporary files** - processes audio entirely in memory
- **Faster transcription** - eliminates file I/O overhead
- **WSL2 optimized** - automatically detects WSL2 limitations
- **Smart clipboard mode** - defaults to clipboard in WSL2 environments
- **Command-line parameters** - override .env settings at runtime

**Workflow:**
1. Position cursor in target application (VS Code, browser, etc.)
2. Press ENTER in terminal to start recording
3. Speak your message
4. Press ENTER to stop recording
5. Text is copied to clipboard automatically
6. **WSL2**: Use Ctrl+V to paste (auto-typing doesn't work in WSL2)
7. **macOS/Windows**: Text may auto-type if supported

## macOS Permissions

The app requires these permissions:
- Microphone access
- Accessibility access (for typing text)
- Input Monitoring (for global hotkeys)

See `../docs/macos-setup.md` for detailed setup instructions.

## Configuration

Edit `.env` to customize:

### General Settings
- `AZURE_OPENAI_API_KEY`: Your Azure OpenAI API key
- `AZURE_OPENAI_ENDPOINT`: Your Azure OpenAI endpoint
- `LANGUAGE`: Transcription language (en, es, fr, auto, etc.)
- `MAX_RECORDING_TIME`: Maximum recording duration
- `REMOVE_FILLER_WORDS`: Enable/disable filler word removal

### Hotkey Version Settings
- `HOTKEY`: Key combination for recording (e.g., shift+alt+r)
- `TYPING_INTERVAL`: Speed of text typing

### Terminal Version Settings  
- `AUTO_TYPE`: Enable/disable automatic typing (true/false)
- `TYPING_DELAY`: Delay before typing starts (seconds, default: 3)

### In-Memory Version Settings
- `MEMORY_PROCESSING`: Enable/disable in-memory processing (true/false)
- `MAX_MEMORY_MB`: Maximum memory usage limit (default: 100)
- `DEBUG_SAVE_TEMP_FILES`: Save debug files for troubleshooting (true/false)
- `MEMORY_USAGE_REPORTING`: Show memory usage information (true/false)
- `AUTO_TYPE`: Auto-typing (disabled by default in WSL2)

### Command-Line Parameters (In-Memory Version)
- `--hotkey`: Force hotkey mode (overrides .env setting)
- `--interactive`: Force interactive terminal mode (overrides .env setting)
- `--hotkey-key`: Set hotkey key (e.g., alt, f9, ctrl)
- `--hold-to-record`: Enable hold-to-record mode for hotkey
- `--no-auto-type`: Disable auto-typing
- `--memory-limit`: Set memory limit in MB
- `--sample-rate`: Set audio sample rate
- `--language`: Set transcription language
- `--max-time`: Set maximum recording time in seconds

**Usage Examples:**
```bash
# Force hotkey mode with F9 key (use Fn+F9 on laptops without dedicated F9)
python voice_transcriber_memory.py --hotkey --hotkey-key f9

# Use middle mouse button as hotkey
python voice_transcriber_memory.py --hotkey --hotkey-key middle

# Force interactive mode with no auto-typing
python voice_transcriber_memory.py --interactive --no-auto-type

# Custom settings for hotkey mode
python voice_transcriber_memory.py --hotkey --hold-to-record --memory-limit 200 --language es

# Override recording settings
python voice_transcriber_memory.py --sample-rate 44100 --max-time 60 --language en
```

## Troubleshooting

### Linux Installation Issues

- **PyAudio build failed**: Install system dependencies first:
  ```bash
  sudo apt-get update
  sudo apt-get install -y portaudio19-dev python3-dev
  ```
  Then retry: `pip install -r requirements.txt`

- **Global hotkeys not working in WSL2**: Use the terminal or in-memory version instead:
  ```bash
  python voice_transcriber_terminal.py
  # OR (recommended for best performance)
  python voice_transcriber_memory.py
  ```
  The standard version's global hotkey detection doesn't work reliably in WSL2 environments due to keyboard input limitations.

- **Auto-typing not working in WSL2**: This is expected behavior. WSL2 cannot send keystrokes to Windows applications. Solutions:
  - Use clipboard mode (text is always copied to clipboard)
  - The in-memory version automatically detects WSL2 and defaults to clipboard mode
  - Use Ctrl+V to paste transcribed text into Windows applications

- **No audio input devices found**: This application requires a physical microphone. Common scenarios where this fails:
  - **Container/Docker environments**: No audio hardware access
  - **Headless servers**: No audio devices available
  - **WSL environments**: Audio device forwarding not configured (see WSL2 setup below)
  - **CI/CD environments**: No audio hardware
  
  **Solutions:**
  - Run on a system with a physical microphone
  - For WSL2: Follow the WSL2 Audio Setup section below
  - For containers: Use `--device=/dev/snd` flag with Docker
  - Test audio devices: `arecord -l` (should show available recording devices)

### WSL2 Audio Setup

**WSL2 can access Windows microphones with proper configuration:**

1. **Install PulseAudio in WSL2**:
   ```bash
   sudo apt update
   sudo apt install pulseaudio pulseaudio-utils alsa-utils
   ```

2. **Install PulseAudio on Windows** (choose one method):
   
   **Method A - Using Chocolatey:**
   ```powershell
   # Run in Windows PowerShell as Administrator
   choco install pulseaudio
   ```
   
   **Method B - Manual Download:**
   - Download PulseAudio for Windows from: https://www.freedesktop.org/wiki/Software/PulseAudio/Ports/Windows/
   - Extract and run `pulseaudio.exe`

3. **Configure PulseAudio in WSL2**:
   ```bash
   # Add to ~/.bashrc or ~/.zshrc
   export PULSE_SERVER="tcp:$(grep nameserver /etc/resolv.conf | awk '{print $2}'):4713"
   export DISPLAY="$(grep nameserver /etc/resolv.conf | awk '{print $2}'):0.0"
   
   # Reload shell configuration
   source ~/.bashrc
   ```

4. **Start PulseAudio on Windows**:
   ```powershell
   # Run in Windows PowerShell
   pulseaudio.exe --load=module-native-protocol-tcp --exit-idle-time=-1 --daemon
   ```

5. **Test Audio in WSL2**:
   ```bash
   # Check if audio devices are detected
   arecord -l
   
   # Test microphone recording (Ctrl+C to stop)
   arecord -f cd test.wav
   
   # Play back the recording
   aplay test.wav
   ```

6. **Run the Application**:
   ```bash
   python voice_transcriber.py
   ```

**Alternative: Using Windows Subsystem for Linux GUI (WSLg)**
- If you have Windows 11 with WSLg, audio should work automatically
- Check with: `echo $WAYLAND_DISPLAY` (should show a value if WSLg is active)

**Quick WSLg Setup (Recommended for Windows 11):**
1. **Install audio packages**:
   ```bash
   sudo apt update
   sudo apt install -y alsa-utils pulseaudio-utils libasound2-plugins pulseaudio
   ```

2. **Configure ALSA to use PulseAudio**:
   ```bash
   cat > ~/.asoundrc << 'EOF'
   pcm.!default {
       type pulse
       server unix:/mnt/wslg/PulseServer
   }
   ctl.!default {
       type pulse
       server unix:/mnt/wslg/PulseServer
   }
   EOF
   ```

3. **Set environment variable**:
   ```bash
   export PULSE_SERVER="unix:/mnt/wslg/PulseServer"
   ```

4. **Test microphone**:
   ```bash
   # Test recording (Ctrl+C to stop)
   timeout 3s parecord --format=s16le --rate=16000 --channels=1 test.wav
   
   # Check if file was created
   ls -la test.wav
   ```

5. **Run the in-memory version (recommended for best performance)**:
   ```bash
   python voice_transcriber_memory.py
   ```

**Important for WSL2 Users:**
- Use `voice_transcriber_memory.py` for best performance (no temp files)
- Auto-typing doesn't work in WSL2 (this is a system limitation)
- Text is always copied to clipboard - use Ctrl+V to paste
- The in-memory version automatically detects WSL2 and optimizes accordingly

### General Issues

- **No microphone detected**: Check microphone permissions
- **Global hotkey not working**: 
  - macOS: Enable Input Monitoring permissions
  - WSL2: Use terminal version (`python voice_transcriber_terminal.py`)
  - **F9 key issues**: On laptops, use **Fn+F9** instead of just F9 (many laptops require the Fn key for function keys)
  - **Mouse button issues**: Middle mouse button may require admin privileges on some systems
- **Text not typing**: 
  - macOS: Enable Accessibility permissions
  - WSL2: Auto-typing doesn't work (system limitation) - use Ctrl+V instead
- **Auto-typing not working**: 
  - WSL2: Expected behavior - use clipboard (Ctrl+V)
  - Other systems: Check that target window has focus and accepts text input

## Version Comparison

| Feature | Standard Version | Terminal Version | In-Memory Version |
|---------|------------------|------------------|-------------------|
| **Global Hotkeys** | ✅ (macOS/Windows) | ❌ | ❌ |
| **WSL2 Compatible** | ❌ | ✅ | ✅ |
| **Auto-typing** | ✅ | ⚠️ (not WSL2) | ⚠️ (not WSL2) |
| **Background Operation** | ✅ | ❌ | ❌ |
| **Clipboard Backup** | ✅ | ✅ | ✅ |
| **Mode Toggle** | ❌ | ✅ (clipboard/auto-type) | ✅ (clipboard/auto-type) |
| **Temp Files** | ✅ | ✅ | ❌ (in-memory) |
| **Performance** | Standard | Standard | **Fastest** |
| **Memory Usage** | Low | Low | **Optimized** |
| **WSL2 Detection** | ❌ | ❌ | ✅ |

**Recommendation:**
- **WSL2 Users**: Use in-memory version (`voice_transcriber_memory.py`) for best performance
- **macOS/Windows**: Use standard version for background operation
- **Development/Testing**: In-memory version for fastest feedback loop
- **Limited Memory**: Use terminal version if memory is constrained

## Performance Comparison

### In-Memory vs File-Based Processing

**Traditional Workflow:**
1. Record → Save to temp file → Read file → Upload → Delete file

**In-Memory Workflow:**
1. Record → Process in memory → Upload buffer → Done

**Benefits of In-Memory Processing:**
- ⚡ **20-50% faster** transcription (no I/O overhead)
- 🔒 **More secure** - no temporary files on disk  
- 💾 **Better for containers** - no file system permissions needed
- 🧹 **No cleanup** required - automatic memory management
- 📊 **Memory usage reporting** - typical 30-second recording uses ~1MB