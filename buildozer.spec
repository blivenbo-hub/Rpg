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

[buildozer]
log_level = 2
warn_on_root = 1

android.permissions = INTERNET
android.api = 34
android.minapi = 24
android.sdk = 34
android.ndk = 27.3.13750724
android.sdk_path = /home/runner/.buildozer/android/platform/android-sdk
android.ndk_path = /usr/local/lib/android/sdk/ndk/27.3.13750724
android.skip_update = True
android.archs = arm64-v8a
android.accept_sdk_license = True
