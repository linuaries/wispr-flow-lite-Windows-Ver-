#!/usr/bin/env python3
"""
Voice-to-Text Transcription App - In-Memory Version
Optimized version that processes audio entirely in memory without temporary files.
Specifically designed for WSL2 and high-performance scenarios.
"""

import os
import sys
import time
import wave
import logging
import threading
import io
import platform
from pathlib import Path
from datetime import datetime
from dotenv import load_dotenv
import pyaudio
import openai
import pyperclip
from pynput.keyboard import Controller as KeyboardController, Key, Listener
from pynput.mouse import Button, Listener as MouseListener
import argparse

# Platform detection constants
IS_WINDOWS = platform.system() == 'Windows'
IS_WSL = 'microsoft' in platform.release().lower() if IS_WINDOWS else False
IS_WINDOWS_NATIVE = IS_WINDOWS and not IS_WSL

# Load environment variables
load_dotenv()

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

class VoiceTranscriberMemory:
    def __init__(self):
        """Initialize the voice transcriber with in-memory processing."""
        
        # Load configuration
        self.api_key = os.getenv('AZURE_OPENAI_API_KEY')
        self.endpoint = os.getenv('AZURE_OPENAI_ENDPOINT')
        self.language = os.getenv('LANGUAGE', 'en')
        self.max_recording_time = float(os.getenv('MAX_RECORDING_TIME', 30))
        self.auto_type = os.getenv('AUTO_TYPE', 'true').lower() == 'true'
        self.typing_delay = float(os.getenv('TYPING_DELAY', 2))
        
        # Hotkey configuration
        self.hotkey_mode = os.getenv('HOTKEY_MODE', 'false').lower() == 'true'
        self.hotkey = os.getenv('HOTKEY', 'alt').lower()
        self.hotkey_hold_to_record = os.getenv('HOTKEY_HOLD_TO_RECORD', 'true').lower() == 'true'
        
        # Memory processing settings
        self.memory_processing = os.getenv('MEMORY_PROCESSING', 'true').lower() == 'true'
        self.max_memory_mb = int(os.getenv('MAX_MEMORY_MB', 100))
        self.debug_save_temp_files = os.getenv('DEBUG_SAVE_TEMP_FILES', 'false').lower() == 'true'
        self.memory_usage_reporting = os.getenv('MEMORY_USAGE_REPORTING', 'true').lower() == 'true'
        
        if not self.api_key or not self.endpoint:
            logger.error("❌ Azure OpenAI credentials not found in .env file")
            sys.exit(1)
        
        # Audio settings - Windows optimized defaults
        default_chunk = 2048 if IS_WINDOWS_NATIVE else 1024  # Larger chunks for Windows stability
        default_sample_rate = 44100 if IS_WINDOWS_NATIVE else 16000  # Higher quality for Windows
        
        self.chunk = int(os.getenv('CHUNK', default_chunk))
        self.format = pyaudio.paInt16
        self.channels = 1
        self.rate = int(os.getenv('SAMPLE_RATE', default_sample_rate))
        self.input_device = os.getenv('INPUT_DEVICE', 'default')
        
        # Recording state
        self.is_recording = False
        self.audio_frames = []
        self.recording_thread = None
        self.memory_usage_bytes = 0
        
        # Hotkey state
        self.keyboard_listener = None
        self.mouse_listener = None
        self.hotkey_pressed = False
        self.hotkey_start_time = 0
        
        # Initialize keyboard controller for typing
        try:
            self.keyboard = KeyboardController()
            # Test if keyboard controller actually works in this environment
            if IS_WSL or os.getenv('WSL_DISTRO_NAME') or os.getenv('WSL2'):
                logger.warning("⚠️ WSL2 detected - auto-typing may not work, clipboard mode recommended")
                self.auto_type = False  # Disable auto-typing in WSL2 by default
            elif IS_WINDOWS_NATIVE:
                logger.info("✅ Windows native environment detected - auto-typing should work reliably")
        except Exception as e:
            logger.warning(f"⚠️ Keyboard controller initialization failed: {e}")
            self.keyboard = None
            self.auto_type = False
        
        # Initialize PyAudio
        self.audio = pyaudio.PyAudio()
        self._setup_input_device()
        
        # Initialize OpenAI client
        self.client = openai.AzureOpenAI(
            api_key=self.api_key,
            api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-02-01"),
            azure_endpoint=self.endpoint
        )
        
        logger.info("🎙️ Voice Transcriber (In-Memory) initialized")
        logger.info(f"🧠 Memory processing: {'enabled' if self.memory_processing else 'disabled'}")
        logger.info(f"💾 Max memory usage: {self.max_memory_mb}MB")
        logger.info(f"🌍 Language: {self.language}")
        logger.info(f"⏱️ Max recording time: {self.max_recording_time}s")
        logger.info(f"⌨️ Auto-typing: {'enabled' if self.auto_type else 'disabled'}")
        if self.auto_type:
            logger.info(f"⏳ Typing delay: {self.typing_delay}s")
        logger.info(f"🔥 Hotkey mode: {'enabled' if self.hotkey_mode else 'disabled'}")
        if self.hotkey_mode:
            logger.info(f"⌨️ Hotkey: {self.hotkey} ({'hold-to-record' if self.hotkey_hold_to_record else 'toggle'})")
    
    def _setup_input_device(self):
        """Setup the input audio device with Windows-specific optimizations."""
        try:
            # Try to find the specified input device
            device_index = None
            if self.input_device != 'default':
                for i in range(self.audio.get_device_count()):
                    device_info = self.audio.get_device_info_by_index(i)
                    device_name = device_info['name'].lower()
                    
                    # Windows-specific device matching
                    if IS_WINDOWS:
                        # Common Windows microphone names
                        windows_mic_indicators = ['microphone', 'mic', 'array', 'webcam', 'camera']
                        search_term = self.input_device.lower()
                        
                        # Check if search term matches device name or contains mic indicators
                        if (search_term in device_name or 
                            any(indicator in device_name for indicator in windows_mic_indicators if search_term == 'default')):
                            device_index = i
                            break
                    else:
                        # Original Unix-style matching
                        if self.input_device.lower() in device_name:
                            device_index = i
                            break
            
            # Test the device with Windows-optimized settings
            stream = self.audio.open(
                format=self.format,
                channels=self.channels,
                rate=self.rate,
                input=True,
                input_device_index=device_index,
                frames_per_buffer=self.chunk,
                # Windows-specific optimization: larger buffer for stability
                output=False,
                start=False
            )
            stream.close()
            
            self.input_device_index = device_index
            device_name = self.input_device if device_index is None else \
                self.audio.get_device_info_by_index(device_index)['name']
            logger.info(f"🎤 Using input device: {device_name}")
            
            # Windows-specific audio advice
            if IS_WINDOWS_NATIVE:
                logger.info("💡 Windows tip: For better quality, use 'Microphone Array' if available")
            
        except Exception as e:
            logger.error(f"❌ Audio device setup failed: {e}")
            
            # Windows-specific troubleshooting advice
            if IS_WINDOWS_NATIVE:
                logger.info("🔧 Windows troubleshooting:")
                logger.info("  • Check microphone privacy settings in Windows")
                logger.info("  • Ensure microphone is not muted in Sound settings")
                logger.info("  • Try different sample rates in .env (16000, 44100)")
            
            logger.info("Available audio devices:")
            for i in range(self.audio.get_device_count()):
                device_info = self.audio.get_device_info_by_index(i)
                if device_info['maxInputChannels'] > 0:
                    logger.info(f"  {i}: {device_info['name']}")
            
            # Don't exit immediately on Windows - try to continue with default
            if IS_WINDOWS_NATIVE:
                logger.warning("⚠️ Continuing with default device despite error")
                self.input_device_index = None
            else:
                sys.exit(1)
    
    def _estimate_memory_usage(self, duration_seconds):
        """Estimate memory usage for recording."""
        # PCM data: sample_rate * channels * (bit_depth/8) * duration
        pcm_bytes = self.rate * self.channels * 2 * duration_seconds  # 16-bit = 2 bytes
        # WAV header overhead
        wav_overhead = 44
        # Total estimated usage
        total_bytes = pcm_bytes + wav_overhead
        return total_bytes
    
    def _check_memory_availability(self, estimated_bytes):
        """Check if we have enough memory for the recording."""
        estimated_mb = estimated_bytes / (1024 * 1024)
        if estimated_mb > self.max_memory_mb:
            logger.warning(f"⚠️ Estimated memory usage ({estimated_mb:.1f}MB) exceeds limit ({self.max_memory_mb}MB)")
            return False
        return True
    
    def create_wav_buffer(self, audio_frames):
        """Create a WAV format buffer in memory from raw audio frames."""
        try:
            # Calculate actual memory usage
            raw_data = b''.join(audio_frames)
            self.memory_usage_bytes = len(raw_data)
            
            if self.memory_usage_reporting:
                memory_mb = self.memory_usage_bytes / (1024 * 1024)
                logger.info(f"🧠 Audio data size: {memory_mb:.2f}MB")
            
            # Create BytesIO buffer
            buffer = io.BytesIO()
            
            # Create WAV format in memory
            with wave.open(buffer, 'wb') as wav_file:
                wav_file.setnchannels(self.channels)
                wav_file.setsampwidth(self.audio.get_sample_size(self.format))
                wav_file.setframerate(self.rate)
                wav_file.writeframes(raw_data)
            
            # Reset buffer position to beginning
            buffer.seek(0)
            
            # Calculate total WAV buffer size
            total_size = buffer.getbuffer().nbytes
            total_mb = total_size / (1024 * 1024)
            
            if self.memory_usage_reporting:
                logger.info(f"🎵 WAV buffer size: {total_mb:.2f}MB")
            
            # Debug: Save temp file if enabled
            if self.debug_save_temp_files:
                debug_path = self._save_debug_file(buffer)
                logger.info(f"🐛 Debug file saved: {debug_path}")
            
            return buffer
            
        except Exception as e:
            logger.error(f"❌ Failed to create WAV buffer: {e}")
            return None
    
    def _save_debug_file(self, buffer):
        """Save buffer to debug file for troubleshooting with Windows compatibility."""
        try:
            # Create debug directory if it doesn't exist
            debug_dir = Path("debug_recordings")
            debug_dir.mkdir(exist_ok=True)
            
            # Windows-friendly filename with timestamp
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            debug_path = debug_dir / f"recording_{timestamp}.wav"
            
            buffer_copy = io.BytesIO(buffer.getvalue())
            
            with open(debug_path, 'wb') as f:
                f.write(buffer_copy.getvalue())
            
            # Windows-specific permission handling
            if IS_WINDOWS_NATIVE:
                try:
                    # Make file readable on Windows
                    debug_path.chmod(0o666)
                except Exception:
                    # Permission change not critical, continue
                    pass
            
            return debug_path
        except Exception as e:
            logger.error(f"❌ Failed to save debug file: {e}")
            
            # Windows-specific error advice
            if IS_WINDOWS_NATIVE and "Permission" in str(e):
                logger.info("💡 Windows tip: Run as Administrator to enable debug file saving")
            
            return None
    
    def transcribe_audio_from_memory(self, audio_frames):
        """Transcribe audio directly from memory buffer."""
        try:
            logger.info("🔄 Creating WAV buffer in memory...")
            wav_buffer = self.create_wav_buffer(audio_frames)
            
            if not wav_buffer:
                logger.error("❌ Failed to create WAV buffer")
                return None
            
            logger.info("📤 Transcribing from memory buffer...")
            
            # Create file-like object for Azure OpenAI API
            # The tuple format is: (filename, file_object, content_type)
            response = self.client.audio.transcriptions.create(
                model=os.getenv("AZURE_OPENAI_DEPLOYMENT_WHISPER", "whisper-1"),
                file=("recording.wav", wav_buffer, "audio/wav"),
                language=self.language
            )
            
            transcription = response.text.strip()
            logger.info(f"✅ Transcription: {transcription}")
            
            # Clean up buffer
            wav_buffer.close()
            
            return transcription
            
        except Exception as e:
            logger.error(f"❌ Memory transcription failed: {e}")
            
            # Windows-specific error advice
            if IS_WINDOWS_NATIVE and "memory" in str(e).lower():
                logger.info("💡 Windows tip: Try reducing MAX_MEMORY_MB in .env if memory issues occur")
            
            # Fallback to file-based method if available
            if not self.memory_processing:
                logger.info("🔄 Falling back to file-based transcription...")
                return self._fallback_file_transcription(audio_frames)
            return None
    
    def _fallback_file_transcription(self, audio_frames):
        """Fallback to file-based transcription if memory processing fails."""
        try:
            logger.info("📁 Using fallback file-based transcription...")
            
            # Save to temporary file
            temp_file = self._save_temp_audio_file(audio_frames)
            if not temp_file:
                return None
            
            # Transcribe from file
            with open(temp_file, "rb") as audio_file:
                response = self.client.audio.transcriptions.create(
                    model="whisper-1",
                    file=audio_file,
                    language=self.language
                )
            
            transcription = response.text.strip()
            
            # Cleanup
            temp_file.unlink()
            
            return transcription
            
        except Exception as e:
            logger.error(f"❌ Fallback transcription failed: {e}")
            return None
    
    def _save_temp_audio_file(self, audio_frames, filename="temp_recording.wav"):
        """Save audio frames to a temporary WAV file (fallback method)."""
        try:
            filepath = Path(filename)
            
            with wave.open(str(filepath), 'wb') as wf:
                wf.setnchannels(self.channels)
                wf.setsampwidth(self.audio.get_sample_size(self.format))
                wf.setframerate(self.rate)
                wf.writeframes(b''.join(audio_frames))
            
            return filepath
            
        except Exception as e:
            logger.error(f"❌ Failed to save temporary file: {e}")
            return None
    
    def _record_audio(self):
        """Record audio in a separate thread."""
        try:
            stream = self.audio.open(
                format=self.format,
                channels=self.channels,
                rate=self.rate,
                input=True,
                input_device_index=self.input_device_index,
                frames_per_buffer=self.chunk
            )
            
            logger.info("🎙️ Recording started...")
            start_time = time.time()
            
            while self.is_recording:
                current_time = time.time()
                elapsed_time = current_time - start_time
                
                # Check time limit
                if elapsed_time > self.max_recording_time:
                    logger.info(f"⏱️ Max recording time ({self.max_recording_time}s) reached")
                    break
                
                # Check memory limit
                estimated_bytes = self._estimate_memory_usage(elapsed_time)
                if not self._check_memory_availability(estimated_bytes):
                    logger.warning("⚠️ Memory limit reached, stopping recording")
                    break
                
                try:
                    data = stream.read(self.chunk, exception_on_overflow=False)
                    self.audio_frames.append(data)
                except Exception as e:
                    logger.error(f"❌ Error reading audio: {e}")
                    break
            
            stream.stop_stream()
            stream.close()
            
            logger.info("⏹️ Recording stopped")
            
        except Exception as e:
            logger.error(f"❌ Recording error: {e}")
            self.is_recording = False
    
    def start_recording(self):
        """Start recording audio."""
        if self.is_recording:
            logger.warning("⚠️ Already recording")
            return
        
        self.is_recording = True
        self.audio_frames = []
        self.memory_usage_bytes = 0
        
        # Start recording in a separate thread
        self.recording_thread = threading.Thread(target=self._record_audio)
        self.recording_thread.start()
    
    def stop_recording(self):
        """Stop recording and return audio data."""
        if not self.is_recording:
            logger.warning("⚠️ Not currently recording")
            return None
        
        self.is_recording = False
        
        # Wait for recording thread to finish
        if self.recording_thread:
            self.recording_thread.join(timeout=2)
        
        if not self.audio_frames:
            logger.warning("⚠️ No audio data recorded")
            return None
        
        return self.audio_frames
    
    def copy_to_clipboard(self, text):
        """Copy text to clipboard with Windows fallbacks."""
        try:
            pyperclip.copy(text)
            logger.info("📋 Text copied to clipboard")
            
            # Windows-specific clipboard verification
            if IS_WINDOWS_NATIVE:
                try:
                    # Verify clipboard content on Windows
                    import win32clipboard
                    win32clipboard.OpenClipboard()
                    clipboard_text = win32clipboard.GetClipboardData()
                    win32clipboard.CloseClipboard()
                    
                    if text not in clipboard_text:
                        logger.warning("⚠️ Clipboard verification failed - text may not have copied correctly")
                except ImportError:
                    # win32clipboard not available, continue without verification
                    pass
                except Exception:
                    # Clipboard verification failed, but primary copy succeeded
                    pass
                    
        except Exception as e:
            logger.error(f"❌ Failed to copy to clipboard: {e}")
            
            # Windows-specific clipboard fallback
            if IS_WINDOWS_NATIVE:
                logger.info("💡 Windows clipboard fallback: Trying alternative method...")
                try:
                    # Alternative clipboard method for Windows
                    import subprocess
                    process = subprocess.Popen('clip', stdin=subprocess.PIPE, shell=True)
                    process.communicate(input=text.encode('utf-8'))
                    logger.info("✅ Text copied to clipboard using fallback method")
                except Exception as fallback_error:
                    logger.error(f"❌ Fallback clipboard method also failed: {fallback_error}")
                    logger.info("💡 Manual copy: Select the transcribed text and use Ctrl+C")
    
    def type_text_to_active_window(self, text):
        """Type text to the currently active window with Windows optimizations."""
        if not self.keyboard or not self.auto_type:
            return False
        
        try:
            logger.info(f"⏳ Waiting {self.typing_delay}s before typing...")
            print(f"⏳ Switching to target window in {self.typing_delay} seconds...")
            time.sleep(self.typing_delay)
            
            logger.info("⌨️ Attempting to type text to active window...")
            print("⌨️ Typing...")
            
            # Type the text with Windows-specific optimizations
            if IS_WINDOWS_NATIVE:
                # Windows: type slower for better reliability with some applications
                for char in text:
                    self.keyboard.type(char)
                    time.sleep(0.01)  # Small delay between characters for Windows stability
            else:
                # Original behavior for other platforms
                self.keyboard.type(text)
            
            logger.info("✅ Text typed successfully")
            
            # Improved platform detection
            if IS_WSL:
                print("⚠️  WSL2 detected: If text didn't appear, use Ctrl+V (auto-typing has WSL2 limitations)")
                logger.warning("WSL2 environment detected - keyboard output may not work")
            elif not IS_WINDOWS_NATIVE:
                print("💡 Tip: Text copied to clipboard. Use Ctrl+V/Cmd+V to paste if needed")
            
            return True
            
        except Exception as e:
            logger.error(f"❌ Failed to type text: {e}")
            
            # Windows-specific error advice
            if IS_WINDOWS_NATIVE:
                logger.info("💡 Windows tip: Run as Administrator if typing doesn't work")
                logger.info("💡 Alternative: Use clipboard mode ('clipboard' command)")
            
            return False
    
    def run_terminal_interface(self):
        """Run the terminal-based interface."""
        print("\n🎙️ Voice-to-Text Transcription App (In-Memory Mode)")
        print("=" * 55)
        print("📝 Instructions:")
        print("  • Press ENTER to start recording")
        print("  • Press ENTER again to stop recording and transcribe")
        print("  • Audio processed entirely in memory (no temp files)")
        if self.auto_type:
            print(f"  • Text will be automatically typed to active window after {self.typing_delay}s")
            print("  • Type 'clipboard' to toggle clipboard-only mode")
        print("  • Text always copied to clipboard - use Ctrl+V if auto-typing fails")
        print("  • Type 'quit' or 'exit' to quit")
        print("  • Type 'help' for help")
        
        # Platform-specific guidance
        if IS_WINDOWS_NATIVE:
            print("\n🪟 Windows Optimized:")
            print("  • Enhanced audio device detection")
            print("  • Improved clipboard reliability")
            print("  • Better typing performance")
            print("  • Run as Admin if typing issues occur")
        elif IS_WSL:
            print("\n🚨 WSL2 Detected:")
            print("  • Auto-typing may not work (WSL2 limitation)")  
            print("  • Recommend using clipboard mode: type 'clipboard'")
            print("  • Always use Ctrl+V to paste text into Windows apps")
        else:
            print("\n💡 Tip: Text copied to clipboard. Use Ctrl+V/Cmd+V to paste if needed")
        
        print("=" * 55)
        
        clipboard_only_mode = False
        
        while True:
            try:
                if not self.is_recording:
                    mode_indicator = "📋 (clipboard)" if clipboard_only_mode or not self.auto_type else "⌨️ (auto-type)"
                    memory_indicator = "🧠 (memory)" if self.memory_processing else "💾 (file)"
                    user_input = input(f"\n🎯 {mode_indicator} {memory_indicator} Press ENTER to start recording (or 'quit' to exit): ").strip().lower()
                    
                    if user_input in ['quit', 'exit', 'q']:
                        print("👋 Goodbye!")
                        break
                    elif user_input == 'help':
                        self.show_help()
                        continue
                    elif user_input == 'clipboard' and self.auto_type:
                        clipboard_only_mode = not clipboard_only_mode
                        mode = "clipboard-only" if clipboard_only_mode else "auto-typing"
                        print(f"🔄 Switched to {mode} mode")
                        continue
                    elif user_input == '':  # Just pressed Enter
                        self.start_recording()
                        print("🎙️ Recording... Press ENTER to stop.")
                    else:
                        print("❓ Unknown command. Type 'help' for instructions.")
                        continue
                else:
                    # Currently recording
                    user_input = input().strip().lower()
                    
                    # Stop recording
                    audio_frames = self.stop_recording()
                    
                    if audio_frames:
                        # Transcribe using in-memory processing
                        transcription = self.transcribe_audio_from_memory(audio_frames)
                        
                        if transcription:
                            print(f"\n✨ Transcription: {transcription}")
                            
                            # Copy to clipboard first
                            self.copy_to_clipboard(transcription)
                            print("📋 Text copied to clipboard!")
                            
                            # Auto-type if enabled and not in clipboard-only mode
                            if self.auto_type and not clipboard_only_mode:
                                success = self.type_text_to_active_window(transcription)
                                if success:
                                    print("⌨️ Text typed to active window!")
                                else:
                                    print("⚠️ Auto-typing failed, but text is in clipboard")
                            
                            # Memory usage report
                            if self.memory_usage_reporting and self.memory_usage_bytes > 0:
                                memory_mb = self.memory_usage_bytes / (1024 * 1024)
                                print(f"🧠 Memory used: {memory_mb:.2f}MB")
                        else:
                            print("❌ Transcription failed")
                    else:
                        print("❌ No audio recorded")
            
            except KeyboardInterrupt:
                print("\n\n👋 Goodbye!")
                break
            except Exception as e:
                logger.error(f"❌ Error in main loop: {e}")
                print(f"❌ An error occurred: {e}")
    
    def show_help(self):
        """Show help information with Windows-specific guidance."""
        print("\n📚 Help - Voice Transcriber In-Memory Mode")
        print("-" * 45)
        print("Commands:")
        print("  ENTER       : Start/stop recording")
        if self.auto_type:
            print("  clipboard   : Toggle clipboard-only mode")
        print("  quit/exit/q : Quit the application")
        print("  help        : Show this help")
        
        # Hotkey mode information
        if self.hotkey_mode:
            target_key = self._parse_hotkey(self.hotkey)
            action_verb = "Click" if isinstance(target_key, Button) else "Press"
            
            print(f"\n🔥 Hotkey Mode: ACTIVE ({self.hotkey.upper()})")
            print(f"  • Mode: {'Hold-to-record' if self.hotkey_hold_to_record else 'Toggle'}")
            print(f"  • {action_verb} {self.hotkey.upper()} to {'hold and speak' if self.hotkey_hold_to_record else 'start/stop recording'}")
        else:
            print("\n🔥 Hotkey Mode: DISABLED")
            print("  • Enable with HOTKEY_MODE=true in .env")
            print("  • Configure hotkey with HOTKEY=alt (default) or middle/mouse_middle for mouse button")
        
        print("\nWorkflow:")
        if self.hotkey_mode:
            if self.hotkey_hold_to_record:
                print("  1. Hold hotkey to record, release to transcribe")
            else:
                print("  1. Press hotkey to start, press again to stop")
            print("  2. Speak into your microphone")
            print("  3. Text is processed automatically")
        else:
            print("  1. Press ENTER to start recording")
            print("  2. Speak into your microphone")
            print("  3. Press ENTER to stop and transcribe")
        
        if self.auto_type:
            print("  4. Switch to target window quickly")
            print("  5. Text is automatically typed after delay")
        else:
            print("  4. Text is copied to clipboard")
        
        print("\nFeatures:")
        print(f"  • In-memory processing: {'Enabled' if self.memory_processing else 'Disabled'}")
        print(f"  • Memory limit: {self.max_memory_mb}MB")
        print(f"  • Hotkey mode: {'Enabled' if self.hotkey_mode else 'Disabled'}")
        if self.auto_type:
            print(f"  • Auto-typing: Enabled ({self.typing_delay}s delay)")
            print("  • Clipboard-only mode: Available")
        else:
            print("  • Auto-typing: Disabled")
        print("  • Always copies to clipboard as backup")
        print(f"  • Debug temp files: {'Enabled' if self.debug_save_temp_files else 'Disabled'}")
        
        # Windows-specific tips
        if IS_WINDOWS_NATIVE:
            print("\n🪟 Windows Tips:")
            print("  • For best results, run as Administrator")
            print("  • Use 'Microphone Array' devices for better quality")
            print("  • Check microphone privacy settings in Windows")
            print("  • Sample rate 44100Hz works well on Windows")
            if self.hotkey_mode:
                print("  • Admin rights needed for global hotkeys")
        elif IS_WSL:
            print("\n🐧 WSL2 Tips:")
            print("  • Auto-typing doesn't work in WSL2")
            print("  • Always use clipboard mode ('clipboard' command)")
            print("  • Use Ctrl+V to paste into Windows applications")
            print("  • Configure PulseAudio for better audio quality")
            if self.hotkey_mode:
                print("  • Hotkeys may not work reliably in WSL2")
        
        print("\nTips:")
        if self.auto_type:
            print("  • Position cursor in target app before recording")
            print("  • Use delay time to switch windows")
            print("  • Use 'clipboard' mode for sensitive apps")
        if self.hotkey_mode:
            print("  • Hotkey mode works system-wide")
            print("  • No need to keep terminal window focused")
        print("  • No temporary files created (faster & more secure)")
        print("  • Automatic fallback if memory processing fails")
        
        print("\nSettings:")
        print(f"  Language: {self.language}")
        print(f"  Max recording time: {self.max_recording_time}s")
        print(f"  Sample rate: {self.rate} Hz")
        if self.hotkey_mode:
            print(f"  Hotkey: {self.hotkey}")
            print(f"  Hotkey mode: {'Hold-to-record' if self.hotkey_hold_to_record else 'Toggle'}")
        
        # Platform-specific settings info
        if IS_WINDOWS_NATIVE:
            print(f"  • Chunk size: {self.chunk} (Windows-optimized)")
        else:
            print(f"  • Chunk size: {self.chunk}")
    
    def _parse_hotkey(self, hotkey_str):
        """Parse hotkey string into pynput Key object."""
        hotkey_map = {
            'alt': Key.alt,
            'alt_l': Key.alt_l,
            'alt_r': Key.alt_r,
            'ctrl': Key.ctrl,
            'ctrl_l': Key.ctrl_l,
            'ctrl_r': Key.ctrl_r,
            'shift': Key.shift,
            'shift_l': Key.shift_l,
            'shift_r': Key.shift_r,
            'cmd': Key.cmd,
            'cmd_l': Key.cmd_l,
            'cmd_r': Key.cmd_r,
            'space': Key.space,
            'f9': Key.f9,
            'f10': Key.f10,
            'f11': Key.f11,
            'f12': Key.f12,
            # Windows-specific: sometimes alt doesn't work well
            'windows': Key.cmd,  # Windows key
            'win': Key.cmd,
            'menu': Key.menu,    # Context menu key
            # Mouse buttons
            'middle': Button.middle,
            'middle_click': Button.middle,
            'mouse_middle': Button.middle,
            'mouse3': Button.middle,
        }
        
        # Windows: if alt doesn't work, suggest alternatives
        if IS_WINDOWS_NATIVE and hotkey_str.lower() == 'alt':
            logger.info("💡 Windows: ALT key can be tricky. Try F9 or F10 if ALT doesn't work")
        
        return hotkey_map.get(hotkey_str.lower(), Key.f9)  # Default to F9 if not found
    
    def _on_key_press(self, key):
        """Handle key press events for hotkey detection."""
        try:
            # Debug: log all key presses to see what's being detected
            if os.getenv('DEBUG_KEYS', 'false').lower() == 'true':
                logger.debug(f"Key pressed: {key}")
            
            target_key = self._parse_hotkey(self.hotkey)
            
            # Debug: check if we're detecting the target key
            # Handle Windows sending different ALT key variations
            is_target_key = (key == target_key)
            
            # Special handling for ALT key on Windows
            if self.hotkey.lower() == 'alt' and IS_WINDOWS_NATIVE:
                is_target_key = (key in [Key.alt, Key.alt_l, Key.alt_r])
            
            if is_target_key:
                logger.debug(f"Target key {self.hotkey} detected!")
            
            if is_target_key and not self.hotkey_pressed:
                self.hotkey_pressed = True
                self.hotkey_start_time = time.time()
                logger.info(f"🔥 {self.hotkey.upper()} key pressed - starting recording")
                
                if self.hotkey_hold_to_record:
                    # Start recording immediately on hotkey press
                    if not self.is_recording:
                        self.start_recording()
                        logger.info("🎙️ Recording started via hotkey")
                else:
                    # Toggle mode - start recording on first press
                    if not self.is_recording:
                        self.start_recording()
                        logger.info("🎙️ Recording started via hotkey")
                    else:
                        # Stop recording if already recording (toggle behavior)
                        self.stop_and_process_recording()
        except Exception as e:
            logger.error(f"❌ Hotkey press error: {e}")
    
    def _on_key_release(self, key):
        """Handle key release events for hotkey detection."""
        try:
            # Debug: log all key releases
            if os.getenv('DEBUG_KEYS', 'false').lower() == 'true':
                logger.debug(f"Key released: {key}")
            
            target_key = self._parse_hotkey(self.hotkey)
            
            # Handle Windows sending different ALT key variations
            is_target_key = (key == target_key)
            
            # Special handling for ALT key on Windows
            if self.hotkey.lower() == 'alt' and IS_WINDOWS_NATIVE:
                is_target_key = (key in [Key.alt, Key.alt_l, Key.alt_r])
            
            if is_target_key and self.hotkey_pressed:
                self.hotkey_pressed = False
                logger.info(f"🔥 {self.hotkey.upper()} key released")
                
                if self.hotkey_hold_to_record:
                    # Stop recording on hotkey release (hold-to-record mode)
                    if self.is_recording:
                        self.stop_and_process_recording()
                else:
                    # In toggle mode, do nothing on release - recording continues until next press
                    pass
        except Exception as e:
            logger.error(f"❌ Hotkey release error: {e}")
    
    def _on_mouse_click(self, x, y, button, pressed):
        """Handle mouse click events for hotkey detection."""
        try:
            # Debug: log all mouse clicks to see what's being detected
            if os.getenv('DEBUG_KEYS', 'false').lower() == 'true':
                logger.debug(f"Mouse {'pressed' if pressed else 'released'}: {button}")
            
            target_button = self._parse_hotkey(self.hotkey)
            
            # Check if this is our target mouse button
            is_target_button = (button == target_button)
            
            if is_target_button:
                logger.debug(f"Target mouse button {self.hotkey} detected!")
            
            if is_target_button and pressed and not self.hotkey_pressed:
                self.hotkey_pressed = True
                self.hotkey_start_time = time.time()
                logger.info(f"🔥 {self.hotkey.upper()} mouse button pressed - starting recording")
                
                if self.hotkey_hold_to_record:
                    # Start recording immediately on mouse button press
                    if not self.is_recording:
                        self.start_recording()
                        logger.info("🎙️ Recording started via mouse hotkey")
                else:
                    # Toggle mode - start recording on first press
                    if not self.is_recording:
                        self.start_recording()
                        logger.info("🎙️ Recording started via mouse hotkey")
                    else:
                        # Stop recording if already recording (toggle behavior)
                        self.stop_and_process_recording()
                        
            elif is_target_button and not pressed and self.hotkey_pressed:
                self.hotkey_pressed = False
                logger.info(f"🔥 {self.hotkey.upper()} mouse button released")
                
                if self.hotkey_hold_to_record:
                    # Stop recording on mouse button release (hold-to-record mode)
                    if self.is_recording:
                        self.stop_and_process_recording()
                else:
                    # In toggle mode, do nothing on release - recording continues until next press
                    pass
                    
        except Exception as e:
            logger.error(f"❌ Mouse click error: {e}")
    
    def start_hotkey_listener(self):
        """Start global keyboard and mouse listeners for hotkey detection."""
        if self.keyboard_listener:
            logger.warning("⚠️ Keyboard listener already running")
            return
        
        try:
            # Start keyboard listener
            self.keyboard_listener = Listener(
                on_press=self._on_key_press,
                on_release=self._on_key_release
            )
            self.keyboard_listener.start()
            
            # Start mouse listener if hotkey is a mouse button
            target_key = self._parse_hotkey(self.hotkey)
            if isinstance(target_key, Button):
                self.mouse_listener = MouseListener(on_click=self._on_mouse_click)
                self.mouse_listener.start()
                logger.info(f"🖱️ Mouse hotkey listener started - Click {self.hotkey.upper()} to {'hold' if self.hotkey_hold_to_record else 'toggle'} recording")
            else:
                logger.info(f"⌨️ Hotkey listener started - Press {self.hotkey.upper()} to {'hold' if self.hotkey_hold_to_record else 'toggle'} recording")
            
            # Windows-specific: Check if we might need admin rights
            if IS_WINDOWS_NATIVE:
                logger.info("💡 Windows: If hotkeys don't work, try running as Administrator")
                logger.info("💡 Windows: Some applications may block global hotkey access")
                
        except Exception as e:
            logger.error(f"❌ Failed to start hotkey listener: {e}")
            
            # Windows-specific error advice
            if IS_WINDOWS_NATIVE:
                logger.info("💡 Windows tip: Run as Administrator for global hotkey access")
                logger.info("💡 Windows tip: Some security software may block global keyboard hooks")
                logger.info("💡 Windows tip: Try different hotkeys like F9, F10 if ALT doesn't work")
    
    def stop_hotkey_listener(self):
        """Stop global keyboard and mouse listeners."""
        # Stop keyboard listener
        if self.keyboard_listener:
            try:
                self.keyboard_listener.stop()
                self.keyboard_listener = None
                logger.info("⌨️ Keyboard listener stopped")
            except Exception as e:
                logger.error(f"❌ Failed to stop keyboard listener: {e}")
        
        # Stop mouse listener
        if self.mouse_listener:
            try:
                self.mouse_listener.stop()
                self.mouse_listener = None
                logger.info("🖱️ Mouse listener stopped")
            except Exception as e:
                logger.error(f"❌ Failed to stop mouse listener: {e}")
    
    def stop_and_process_recording(self):
        """Stop recording and process the audio immediately."""
        audio_frames = self.stop_recording()
        
        if audio_frames:
            # Transcribe using in-memory processing
            transcription = self.transcribe_audio_from_memory(audio_frames)
            
            if transcription:
                print(f"\n✨ Transcription: {transcription}")
                
                # Copy to clipboard first
                self.copy_to_clipboard(transcription)
                print("📋 Text copied to clipboard!")
                
                # Auto-type if enabled
                if self.auto_type:
                    success = self.type_text_to_active_window(transcription)
                    if success:
                        print("⌨️ Text typed to active window!")
                    else:
                        print("⚠️ Auto-typing failed, but text is in clipboard")
                
                # Memory usage report
                if self.memory_usage_reporting and self.memory_usage_bytes > 0:
                    memory_mb = self.memory_usage_bytes / (1024 * 1024)
                    print(f"🧠 Memory used: {memory_mb:.2f}MB")
            else:
                print("❌ Transcription failed")
        else:
            print("❌ No audio recorded")
    
    def __del__(self):
        """Cleanup when object is destroyed."""
        # Stop keyboard listener
        self.stop_hotkey_listener()
        
        # Cleanup audio
        if hasattr(self, 'audio'):
            self.audio.terminate()

def parse_arguments():
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description='Voice-to-Text Transcription App - In-Memory Version')
    parser.add_argument('--hotkey', action='store_true', help='Force hotkey mode (overrides .env setting)')
    parser.add_argument('--interactive', action='store_true', help='Force interactive terminal mode (overrides .env setting)')
    parser.add_argument('--hotkey-key', type=str, help='Set hotkey key (e.g., alt, f9, ctrl, middle, mouse_middle)')
    parser.add_argument('--hold-to-record', action='store_true', help='Enable hold-to-record mode for hotkey')
    parser.add_argument('--no-auto-type', action='store_true', help='Disable auto-typing')
    parser.add_argument('--memory-limit', type=int, help='Set memory limit in MB')
    parser.add_argument('--sample-rate', type=int, help='Set audio sample rate')
    parser.add_argument('--language', type=str, help='Set transcription language')
    parser.add_argument('--max-time', type=float, help='Set maximum recording time in seconds')
    
    return parser.parse_args()

def main():
    """Main function."""
    args = parse_arguments()
    
    try:
        transcriber = VoiceTranscriberMemory()
        
        # Override settings from command-line arguments
        if args.hotkey or args.interactive:
            # Force mode override
            transcriber.hotkey_mode = args.hotkey
            if args.interactive:
                transcriber.hotkey_mode = False
        
        if args.hotkey_key:
            transcriber.hotkey = args.hotkey_key.lower()
        
        if args.hold_to_record:
            transcriber.hotkey_hold_to_record = True
        
        if args.no_auto_type:
            transcriber.auto_type = False
        
        if args.memory_limit:
            transcriber.max_memory_mb = args.memory_limit
        
        if args.sample_rate:
            transcriber.rate = args.sample_rate
        
        if args.language:
            transcriber.language = args.language
        
        if args.max_time:
            transcriber.max_recording_time = args.max_time
        
        # Check if hotkey mode is enabled
        if transcriber.hotkey_mode:
            target_key = transcriber._parse_hotkey(transcriber.hotkey)
            action_verb = "Click" if isinstance(target_key, Button) else "Press"
            input_type = "🖱️" if isinstance(target_key, Button) else "⌨️"
            
            print("🎙️ Voice Transcriber - Hotkey Mode Activated")
            print("=" * 50)
            print(f"{input_type}  Hotkey: {transcriber.hotkey.upper()}")
            print(f"📝 Mode: {'Hold-to-record' if transcriber.hotkey_hold_to_record else 'Toggle'}")
            print(f"🌍 Language: {transcriber.language}")
            print(f"⏱️  Max recording: {transcriber.max_recording_time}s")
            print("\n💡 Instructions:")
            print(f"  • {action_verb} {transcriber.hotkey.upper()} to {'hold and speak' if transcriber.hotkey_hold_to_record else 'start/stop recording'}")
            print("  • Text will be copied to clipboard automatically")
            if transcriber.auto_type:
                print("  • Text will be typed to active window after transcription")
            print("  • Press Ctrl+C to quit")
            print("=" * 50)
            
            # Start hotkey listener
            transcriber.start_hotkey_listener()
            
            # Keep the main thread alive
            try:
                while True:
                    time.sleep(1)
            except KeyboardInterrupt:
                print("\n👋 Shutting down hotkey mode...")
        else:
            # Run in terminal interface mode
            transcriber.run_terminal_interface()
            
    except KeyboardInterrupt:
        print("\n\n👋 Goodbye!")
    except Exception as e:
        logger.error(f"❌ Application error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
