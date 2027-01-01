# Other people's work

Full licence texts are in `game-folder/Voice Reader/licences/` and `tools/licences/`. In the download they are in `Voice Reader/licences/`,
and beside each Python part in `Voice Reader/.venv/Scripts/Lib/site-packages/`.

## In this repository and in the download

| Part | Licence | Notes |
|---|---|---|
| [qwentts.cpp](https://github.com/ServeurpersoCom/qwentts.cpp) | MIT | Inside `engine.zip`, slightly changed. See `engine/` |
| [ggml](https://github.com/ggml-org/ggml), [cpp-httplib](https://github.com/yhirose/cpp-httplib), [yyjson](https://github.com/ibireme/yyjson) | MIT | Inside `engine.zip` |
| MinGW-w64 winpthreads | MIT and BSD | Inside `engine.zip` |
| GCC runtime | GPL 3 with the GCC Runtime Library Exception | Inside `engine.zip` |
| Ork grunts and nose breaths | CC0 | Recordings by tompallant, felix.blume, higginsdj and Adam_N on freesound.org. See `ork sounds.txt` |
| Saved voices (`acting/voices`) | Made for this project | Computer-made voices. Made with Qwen3-TTS. Some were guided by sounds from Kokoro, Supertonic and the Norwegian Piper voice "talesyntese" (CC0) |

## Only in the download (Wayward-Voice-Reader.zip), unchanged

| Part | Licence | Source |
|---|---|---|
| BepInEx 5.4.23.6, UnityDoorstop | LGPL 2.1 | [BepInEx](https://github.com/BepInEx/BepInEx/tree/v5.4.23.6), [UnityDoorstop](https://github.com/NeighTools/UnityDoorstop) |
| HarmonyX, MonoMod, Mono.Cecil (inside BepInEx) | MIT | [HarmonyX](https://github.com/BepInEx/HarmonyX), [MonoMod](https://github.com/MonoMod/MonoMod), [Cecil](https://github.com/jbevain/cecil) |
| Python 3.11.18 | Python licence and others, in `.venv/Scripts/LICENSE.txt` | [python-build-standalone 20261215](https://github.com/astral-sh/python-build-standalone/releases/tag/20261215) |
| eSpeak NG 1.52.0 (packed by espeakng-loader 0.2.4) | GPL 3 | [eSpeak NG 1.52.0](https://github.com/espeak-ng/espeak-ng/tree/1.52.0), [espeakng-loader](https://github.com/thewh1teagle/espeakng-loader) |
| phonemizer 3.6.0, gender-guesser 0.4.0 | GPL 3 | The download holds their source. Also [phonemizer](https://github.com/bootphon/phonemizer), [gender-guesser](https://pypi.org/project/gender-guesser/) |
| kokoro-onnx, onnxruntime, sounddevice, PortAudio, cffi, attrs | MIT | [PyPI](https://pypi.org) |
| numpy, protobuf, joblib, cloudpickle, pycparser | BSD and others | [PyPI](https://pypi.org) |
| packaging, flatbuffers | Apache 2.0 or BSD | [PyPI](https://pypi.org) |
| dlinfo, typing_extensions | MIT, Python licence | [PyPI](https://pypi.org) |
| Microsoft Visual C++ runtime files | Microsoft's terms for files that may be shared with a program | [msvc-runtime](https://pypi.org/project/msvc-runtime/) |

The exact versions are in `tools/requirements.lock`. Because the download holds GPL 3 parts, the download as a whole is shared under GPL 3.
Our own code stays under the MIT licence.

## Fetched the first time it runs

| Part | Licence |
|---|---|
| [Qwen3-TTS](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign), by the Qwen team, [packed smaller](https://huggingface.co/Serveurperso/Qwen3-TTS-GGUF) by Serveurperso | Apache 2.0 |
| [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) | Apache 2.0 |
| [Supertonic 3](https://huggingface.co/Supertone/supertonic-3), by Supertone, packed by [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) | [OpenRAIL-M](https://huggingface.co/Supertone/supertonic-3/blob/main/LICENSE). It has rules on use, such as no harming or deceiving people |

The Wayward Realms belongs to OnceLost Games. Nothing from the game is included.
