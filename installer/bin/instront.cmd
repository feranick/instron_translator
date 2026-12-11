@echo off
rem instront - the instron-translator command line (installed by instront-setup)
"%~dp0..\python\python.exe" -m instron_translator.cli %*
