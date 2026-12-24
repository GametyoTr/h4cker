[app]
title = GhostShell
package.name = ghostshell
package.domain = org.ghostshell
source.dir = .
source.include_exts = py,png,jpg,kv,atlas
version = 0.2.0
requirements = python3,kivy==2.3.1,pillow
orientation = landscape
fullscreen = 0
android.permissions = INTERNET,ACCESS_NETWORK_STATE,ACCESS_WIFI_STATE,CAMERA
android.api = 33
android.minapi = 21
android.build_tools_version = 35.0.0
android.accept_sdk_license = True
android.archs = arm64-v8a
android.sdk_path = /usr/local/lib/android/sdk
p4a.branch = v2026.05.09

[buildozer]
log_level = 2
warn_on_root = 1
