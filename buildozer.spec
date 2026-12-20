[app]
title = Pocket Party RPG
package.name = pocketpartyrpg
package.domain = org.example.rpg
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,dat
version = 0.1.0
requirements = python3==3.11.10,kivy
orientation = portrait
fullscreen = 0
android.api = 34
android.minapi = 24
android.ndk = 27c
android.archs = arm64-v8a
android.sdk_path = /home/runner/.buildozer/android/platform/android-sdk
android.accept_sdk_license = True
android.skip_update = 1
p4a.branch = develop

[buildozer]
log_level = 2
warn_on_root = 1
