[app]
title = FlowCleanAI Smart Inpainting
package.name = flowcleanai
package.domain = com.flowcleanai
source.dir = .
source.include_exts = py,png,jpg,jpeg,kv
version = 1.1.0
requirements = python3,kivy==2.3.0,pillow,plyer,numpy,opencv
orientation = portrait
fullscreen = 0
android.api = 32
android.minapi = 24
android.ndk = 25b
android.build_tools_version = 33.0.2
android.permissions = READ_EXTERNAL_STORAGE,WRITE_EXTERNAL_STORAGE
android.accept_sdk_license = True
android.archs = arm64-v8a
p4a.bootstrap = sdl2
p4a.branch = v2024.01.21
[buildozer]
log_level = 2
warn_on_root = 1
