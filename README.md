# Salvaged Component Notebook

A Windows desktop notebook for sorting and testing salvaged electronic components.

## Download
Get **SalvagedComponentNotebook_Setup.exe** from the [latest release](../../releases/latest) and run it.

Your data stays in `%USERPROFILE%\SalvagedComponentNotebook`.

## Run from source
    py -m pip install -r requirements.txt
    py app.py

## Publish a new version
1. Change the code, and raise `AppVersion` in `setup.iss`.
2. Create a release tag such as `v1.0`. GitHub builds the installer and attaches it to the release.

To build on your own PC instead, run `Build_Setup.bat`.

Never commit `components.db` or `settings.json`: they hold your data and API key.
