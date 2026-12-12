## rtxrcontent.py

helper script to push content to device 

### Installation:

create a virutal environment
```
python3 -m venv .venv
```

activate it
```
source .venv/bin/activate
```

install dependencies
```
pip install click
```


to use the script, activate the virtual environment.


### Push content directories to default device rt-xr-player directory:
```
./rtxrcontent.py push awards ar-video-plane furnitures studio_apartment
```

A pushed directory is zipped, pushed and unzipped on the device, and then made readable for every user (`chmod -R a+rX`): on a Meta Quest 3 (Android 14) the files that `unzip` creates can only be read by the shell user, not by the app.

The tests of the script need no device: `python3 -m pytest tests`.

### Create and push config file to default device rt-xr-player directory:
```
./rtxrcontent.py config awards ar-video-plane furnitures studio_apartment
```

Without arguments, the config file lists the scenes of all content directories:
```
./rtxrcontent.py config
```