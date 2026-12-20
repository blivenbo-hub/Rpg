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

# Android build targets (adjust API/NDK as needed in your build environment)
android.permissions = INTERNET
android.api = 34
android.minapi = 24
android.archs = arm64-v8a
