 [app]
title = Image Cropper
package.name = imagecropper
package.domain = com.flowcleanai
source.dir = .
source.include_exts = py,png,jpg,jpeg,kv
version = 1.0.0
requirements = python3,kivy==2.3.0,pillow,plyer
orientation = portrait
fullscreen = 0
android.api = 32
android.minapi = 23
android.ndk = 25b
android.permissions = READ_EXTERNAL_STORAGE,WRITE_EXTERNAL_STORAGE
android.accept_sdk_license = True
android.archs = arm64-v8a
p4a.bootstrap = sdl2
[buildozer]
log_level = 2
warn_on_root = 1
