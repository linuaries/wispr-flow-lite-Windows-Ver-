# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Activate Virtual Envrionment of Python
```bash
source .venv/Scripts/activate
```

## Project Overview

WisprFlow Lite is a voice-to-text transcription application with a Python CLI version. It provides system-wide voice dictation using OpenAI's Whisper API with push-to-talk functionality.

## Core Architecture

### Python CLI Version (`python-cli/`)
- **`voice_transcriber.py`**: Main application with global hotkey support
- **`voice_transcriber_memory.py`**: In-memory optimized version for WSL2
- **`install.py`**: Automated setup script for all platforms
- **`main.py`**: Simple entry point

### Key Components
- **Audio Recording**: PyAudio with automatic device selection
- **Transcription**: OpenAI Whisper API with Azure OpenAI support
- **Keyboard Monitoring**: pynput for global hotkeys
- **Text Injection**: pyautogui for system-wide typing
- **Configuration**: python-dotenv environment management

### Configuration Files
- **`.env_example`**: Template with all available settings
- **`requirements.txt`**: Python dependencies
- **`pyproject.toml`**: Modern Python packaging configuration

## Development Commands

### Environment Setup
```bash
cd python-cli

# Create virtual environment
python -m venv venv

# Activate virtual environment
# Windows: venv\Scripts\activate
# macOS/Linux: source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Alternative: Use uv for faster installation
uv pip install -r requirements.txt
```

### Running the Application
```bash
# Standard version with global hotkeys
python voice_transcriber.py

# In-memory optimized version (recommended for WSL2)
python voice_transcriber_memory.py

# Hotkey mode with F9 key (use Fn+F9 on laptops without dedicated F9)
python voice_transcriber_memory.py --hotkey --hotkey-key f9

# Run with debug logging
DEBUG=1 python voice_transcriber.py

# Use automated installer
python install.py
```

### Configuration Management
```bash
# Copy and configure environment
cp .env_example .env
# Edit .env with your API keys and settings

# Key configuration options:
# - AZURE_OPENAI_API_KEY: Azure OpenAI API key
# - AZURE_OPENAI_ENDPOINT: Azure endpoint URL
# - LANGUAGE: Transcription language (en, es, fr, auto)
# - MAX_RECORDING_TIME: Maximum recording duration
# - MEMORY_PROCESSING: Enable in-memory processing
# - AUTO_TYPE: Enable automatic typing
```

### Code Quality & Testing
```bash
# Format code with black
black voice_transcriber.py voice_transcriber_memory.py

# Lint with flake8
flake8 voice_transcriber.py voice_transcriber_memory.py

# Type checking with mypy
mypy voice_transcriber.py voice_transcriber_memory.py --ignore-missing-imports

# Quick audio device test
python -c "import pyaudio; p = pyaudio.PyAudio(); print([(i, p.get_device_info_by_index(i)['name']) for i in range(p.get_device_count())])"

# API connectivity test
python -c "from openai import OpenAI; import os; client = OpenAI(api_key=os.getenv('OPENAI_API_KEY')); print('API connection successful')"
```

## Platform-Specific Setup

### macOS Requirements
- Microphone permissions
- Accessibility permissions for keyboard monitoring  
- Input Monitoring permissions for global hotkeys
- See `docs/macos-setup.md` for detailed instructions

### WSL2 Setup (Recommended)
- Use `voice_transcriber_memory.py` for best performance
- Auto-typing disabled by default in WSL2
- Text automatically copied to clipboard
- Manual paste required (Ctrl+V)
- **Hotkey note**: F9 key may not work in WSL2 - use terminal mode instead

### Linux Dependencies
```bash
# Ubuntu/Debian
sudo apt-get update
sudo apt-get install -y portaudio19-dev python3-dev

# Fedora
sudo dnf install portaudio-devel python3-devel
```

## Key Design Patterns

- **Singleton Pattern**: Single instance manages all components
- **Observer Pattern**: Keyboard listener triggers recording state
- **Factory Pattern**: Audio device selection with fallbacks
- **Decorator Pattern**: @retry for API call resilience
- **Memory Management**: In-memory processing for performance

## Error Handling Strategy

- Graceful degradation for missing permissions
- Automatic retry for transient API failures (tenacity library)
- Comprehensive resource cleanup in destructors
- Device availability monitoring during recording

## Development Testing

Manual testing involves:
- Verifying microphone permissions and audio device detection
- Testing transcription accuracy with various speech patterns
- Validating text injection across different applications
- Confirming proper resource cleanup after interruption
- **Hotkey testing**: Verify F9 key works (use Fn+F9 on laptops without dedicated F9 keys)

### Quick Testing Commands
```bash
# Test audio device detection
python -c "import pyaudio; p = pyaudio.PyAudio(); print([(i, p.get_device_info_by_index(i)['name']) for i in range(p.get_device_count())])"

# Verify environment variables
python -c "from dotenv import load_dotenv; load_dotenv(); import os; print('API key present:', bool(os.getenv('OPENAI_API_KEY')))"

# Test basic recording functionality
python -c "
import pyaudio
import time

p = pyaudio.PyAudio()
stream = p.open(format=pyaudio.paInt16, channels=1, rate=16000, input=True, frames_per_buffer=1024)
print('Recording for 2 seconds...')
frames = []
for _ in range(0, int(16000 / 1024 * 2)):
    data = stream.read(1024)
    frames.append(data)
stream.stop_stream()
stream.close()
p.terminate()
print('Recording complete -', len(frames), 'frames captured')
"
```

## Architecture Notes

### Threading Model
- Main thread: Keyboard listener and state management
- Worker thread: Audio recording (prevents UI blocking)
- Async operations: API calls with retry logic

### Memory Management
- Temporary file cleanup with automatic deletion
- Audio frame buffering with size limits
- Resource cleanup in destructors (__del__ methods)
- In-memory processing optimization

### Error Recovery
- Automatic device reconnection on failure
- Graceful API failure handling with retries
- Comprehensive logging for debugging
- User-friendly error messages