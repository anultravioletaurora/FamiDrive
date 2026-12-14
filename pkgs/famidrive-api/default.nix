{ writers, python3Packages }:

writers.writePython3Bin "famidrive-api" {
  libraries = [ python3Packages.fastapi python3Packages.uvicorn ];
  flakeIgnore = [ "E501" ];   # line-length only
} (builtins.readFile ./famidrive_api.py)
