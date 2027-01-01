# The voice engine

`game-folder/Voice Reader/acting/engine.zip` holds `tts-server.exe`, a Windows build of
[qwentts.cpp](https://github.com/ServeurpersoCom/qwentts.cpp) (MIT) at commit `f7e9ad57`, with `voice_design_latents.patch` applied.
The patch lets a saved voice also be told how to feel.

- sha256 of `tts-server.exe`: `dbbce0f8e79eaa5712954ec298c19074929d597b1642703abb150abbcdde165a`
- Built with MinGW-w64 (posix threads), CMake Release, static, `GGML_VULKAN=ON`, `GGML_NATIVE=OFF`,
  `GGML_AVX=ON`, `GGML_AVX2=ON`, `GGML_FMA=ON`, `GGML_F16C=ON`, `GGML_BMI2=ON`, `GGML_OPENMP=OFF`, then stripped.
- It needs a processor with AVX2 and a Vulkan driver. Without them the reader uses its simpler voices.
