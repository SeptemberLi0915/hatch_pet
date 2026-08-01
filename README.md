# Hatch Pet — Spider-Man Desktop Pet

A lightweight, always-on-top Spider-Man desktop pet built with Python, Tkinter, and Pillow. The pet swings and bobs around an invisible top pivot, shows speech bubbles on click, and can be dragged anywhere on the screen.

## Features

- Pixel-art sprite support with automatic background removal
- Pendulum-like swinging motion (simple harmonic motion around a pivot above the feet)
- Scheduled auto-animations that alternate between swinging and vertical bobbing
- Left-click to show a task/memo from local text files
- Double-click to show a random Spider-Man quote from `quotes.txt`
- Right-click menu to exit
- Fully transparent, frameless window using a magenta chroma key
- Optional vector fallback when no sprite image is present

## Requirements

- Python 3.7+
- Pillow (for image loading and transparency)

Install Pillow if missing:

```bash
pip install pillow
```

## Project Structure

```
hatch-pet/
├── src/
│   ├── spidey_pet.py      # Main application
│   ├── spidey.png         # Transparent pixel-art sprite
│   ├── spidey.auto.png    # Auto-extracted transparent sprite
│   ├── quotes.txt         # Random quotes for double-click bubble
│   └── todo.txt           # Task/memo source for single-click bubble
├── pyproject.toml
└── README.md
```

## Running the Pet

From the project root:

```bash
python src\spidey_pet.py
```

Or on Linux/macOS:

```bash
python src/spidey_pet.py
```

## Controls

| Action | Result |
| --- | --- |
| Left click | Show the next to-do/memo in a speech bubble |
| Double left click | Show a random Spider-Man quote |
| Drag | Move the pet anywhere on the desktop |
| Right click | Open the context menu (Exit) |

## Customization

Key parameters in `src/spidey_pet.py`:

| Parameter | Location | Purpose |
| --- | --- | --- |
| `scale` | Near `self.scale = 0.5` | Sprite scale (0.0–1.0). 0.5 is 50% of original size. |
| `auto_amp` | Auto swing block | Swing amplitude in radians. |
| `auto_freq` | Auto swing block | Swing frequency in Hz. |
| `auto_period` | Auto swing block | Seconds between automatic animations. |
| `bob_amp` | Bobbing block | Vertical bob distance in pixels. |
| `pivot_up_px` | Initialization | Distance from the sprite top to the swing pivot. Increase for a more obvious "hanging" effect. |
| `left_pad_for_bubble` | Initialization | Extra left padding for the speech bubble. |

Adjust these values, save the file, and restart the pet.

## Adding Your Own Sprite

1. Replace `src/spidey.png` with your pixel-art image.
2. If the background is not already transparent, place a raw screenshot as `src/spidey_raw.png`.
3. The program will run `_extract_transparent_sprite()` to remove the background while preserving black outlines.

## Adding Quotes or Tasks

- Edit `src/quotes.txt` to add more quotes (one per line).
- Edit `src/todo.txt` to add tasks (one per line, the first non-empty/non-comment line is shown).

## License

This is a personal project. Use and modify as you like.
