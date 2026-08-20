# importing necessary libraries
import pyttsx3
import speech_recognition as sr
from datetime import datetime
import re
import ast
import operator

#=======================
# TEXT TO SPEECH
#=======================
# Windows ke liye reliable voice output.
# PowerShell/System.Speech ko primary rakha gaya hai.
# pyttsx3 ko backup ke roop me use kiya jayega.

import subprocess
import shutil
import base64
import threading

try:
    import pyttsx3
except Exception:
    pyttsx3 = None

engine = None
TTS_READY = False

# pyttsx3 backup engine initialize
if pyttsx3 is not None:
    try:
        engine = pyttsx3.init()
        engine.setProperty("rate", 170)
        engine.setProperty("volume", 1.0)

        voices = engine.getProperty("voices")
        if voices:
            # English voice prefer karo, warna first available voice
            selected_voice = None
            for voice in voices:
                info = (
                    str(getattr(voice, "name", "")) + " " +
                    str(getattr(voice, "id", ""))
                ).lower()

                if "english" in info or "zira" in info or "david" in info:
                    selected_voice = voice
                    break

            if selected_voice is None:
                selected_voice = voices[0]

            engine.setProperty("voice", selected_voice.id)

        TTS_READY = True
    except Exception as e:
        engine = None
        TTS_READY = False
        print("pyttsx3 initialization error:", e)


def powershell_speak(text):
    """Windows System.Speech se voice output karta hai."""
    powershell = shutil.which("powershell.exe") or shutil.which("powershell")

    if not powershell:
        print("PowerShell not found.")
        return False

    try:
        # Base64 encoded PowerShell command:
        # isse quotes, apostrophes aur special characters ki problem nahi hogi.
        safe_text = str(text).replace("\r", " ").replace("\n", " ")
        ps_command = (
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            "$s.Volume = 100; "
            "$s.Rate = 0; "
            "$s.Speak([Console]::In.ReadToEnd()); "
            "$s.Dispose();"
        )

        encoded = base64.b64encode(
            ps_command.encode("utf-16le")
        ).decode("ascii")

        result = subprocess.run(
            [
                powershell,
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy", "Bypass",
                "-EncodedCommand", encoded
            ],
            input=safe_text,
            text=True,
            capture_output=True,
            timeout=60
        )

        if result.returncode == 0:
            return True

        print("PowerShell TTS failed:", result.stderr.strip())
        return False

    except Exception as e:
        print("PowerShell TTS error:", e)
        return False


_tts_lock = threading.Lock()

def speak(text):
    """Assistant ka text screen par bhi print karega aur voice me bhi bolega."""
    text = str(text)
    print("AI Bot:", text)

    # Ek waqt me sirf ek voice output chale.
    with _tts_lock:

        # PRIMARY: Windows System.Speech
        if powershell_speak(text):
            return

        # BACKUP: pyttsx3
        if TTS_READY and engine is not None:
            try:
                engine.stop()
                engine.say(text)
                engine.runAndWait()
                return
            except Exception as e:
                print("pyttsx3 voice output error:", e)

        print("VOICE OUTPUT ERROR: No working text-to-speech engine found.")


#=========================
# SPEECH RECOGNITION
#=========================
recognizer = sr.Recognizer()
recognizer.energy_threshold = 300
recognizer.dynamic_energy_threshold = True
recognizer.pause_threshold = 0.8
recognizer.non_speaking_duration = 0.4

# Calibrate microphone only once instead of every time
try:
    microphone = sr.Microphone()
    with microphone as source:
        print("Calibrating microphone...")
        recognizer.adjust_for_ambient_noise(source, duration=1)
        print("Microphone ready.")
except Exception as e:
    microphone = None
    print("Microphone initialization error:", e)

def listen():
    if microphone is None:
        speak("Microphone is not available.")
        return ""

    with microphone as source:
        print("Listening...")
        try:
            audio = recognizer.listen(
                source,
                timeout=5,
                phrase_time_limit=15
            )

        except sr.WaitTimeoutError:
            speak("I did not hear anything.")
            return ""

    try:
        text = recognizer.recognize_google(audio)
        print("You: ", text)
        return text.lower().strip()

    except sr.UnknownValueError:
        speak("Sorry, I could not understand you.")
        return ""

    except sr.RequestError:
        speak("Speech recognition service is not available. Please check your internet connection.")
        return ""
    except Exception as e:
        print("Speech recognition error:", e)
        speak("There was a problem with speech recognition.")
        return ""


#=========================
#SAFE CALCULATOR
#=========================
operators = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.USub: operator.neg
}

def safe_eval(node):
    if isinstance(node, ast.Expression):
        return safe_eval(node.body)

    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)):
            return node.value

    if isinstance(node, ast.BinOp):
        if type(node.op) in operators:
            return operators[type(node.op)](
                safe_eval(node.left),
                safe_eval(node.right)
            )

    if isinstance(node, ast.UnaryOp):
        if type(node.op) in operators:
            return operators[type(node.op)](
                safe_eval(node.operand)
            )

    raise ValueError("Invalid expression")

def calculate(user_input):

    expression = user_input.lower()

    # Remove calculate word

    expression = expression.replace(
        "calculate",
        ""
    )

    # Convert voice words into operators

    replacements = [

        ("multiplied by", "*"),
        ("multiply by", "*"),
        ("times", "*"),
        ("into", "*"),

        ("divided by", "/"),
        ("divide by", "/"),
        ("over", "/"),
        ("by", "/"),

        ("plus", "+"),
        ("minus", "-"),

        ("multiply", "*"),
        ("divide", "/")
    ]

    for word, symbol in replacements:

        expression = expression.replace(
            word,
            symbol
        )

    expression = expression.strip()

    # Check valid mathematical expression

    if not re.fullmatch(
        r"[0-9+\-*/().\s]+",
        expression
    ):

        speak(
            "Please say a calculation such as 25 plus 30."
        )

        return

    try:

        tree = ast.parse(
            expression,
            mode="eval"
        )

        result = safe_eval(tree)

        speak(
            "The answer is " + str(result)
        )

    except ZeroDivisionError:

        speak(
            "You cannot divide by zero."
        )

    except Exception:

        speak(
            "Sorry, I could not calculate it."
        )

#==============================
# START ASSISTANT
#==============================

speak("Hello! I am your Python AI assistant. Created by Shivam.")

#===================
#MAIN LOOP
#===================
while True:
    #Voice input
    user_input = listen()
   
    # Ignore empty/failed voice input
    if not user_input:
        continue

    # EXIT
    if user_input in ("exit", "stop", "quit", "goodbye") or "exit assistant" in user_input:
        speak("Goodbye!")
        break

    # HELLO
    if "hello" in user_input or "hii" in user_input:
        speak("Hello! how may i assist you?")
    
    # HOW ARE YOU
    elif "how are you" in user_input or "how r u" in user_input:
        speak("I am fine. How are you")
    
    # WHAT ARE YOU DOING
    elif "what are you doing" in user_input or "what r u doing" in user_input:
        speak("Nothing! Now I suggest you and guide you")
    
    # WHAT CAN YOU DO
    elif "what can you do" in user_input:
        speak("I do many operations like calculation, Intertainment and many more operations and also try to make happy of my user")
    
    # TIME
    elif "time" in user_input or "what time" in user_input:
        current_time = datetime.now().strftime("%H:%M:%S")
        speak("The current time is " + current_time)
    
    # CALCULATOR
    elif (
        "calculate" in user_input
        or "plus" in user_input
        or "minus" in user_input
        or "multiply" in user_input
        or "multiplied" in user_input
        or "into" in user_input
        or "divide" in user_input
        or "divided" in user_input
        or "by" in user_input
    ):

        calculate(user_input)
        


    else:
        speak("Sorry, I don't know that yet.")
    
