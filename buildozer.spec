[app]
title = Pocket Party RPG
package.name = pocketpartyrpg
package.domain = org.example.rpg
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,dat
version = 0.1.0
requirements = python3,kivy
orientation = portrait
fullscreen = 0
android.sdk_path = /home/runner/.buildozer/android/platform/android-sdk
android.ndk_path = /home/runner/.buildozer/android/platform/android-ndk-r28c

[buildozer]
log_level = 2
warn_on_root = 1

android.permissions = INTERNET
android.api = 34
android.minapi = 24
android.sdk = 34
android.ndk = 28c
android.archs = arm64-v8a
android.skip_update = 1
android.accept_sdk_license = True
