Torchlight for the RG353V - Torchlight Rekindled built for ArkOS
=================================================================

Torchlight (Runic Games, 2009) as it was on the Xbox 360, on the Anbernic RG353V: Torchlight Rekindled, an
engine that reads your own copy of the game and follows Runic's Xbox 360 version (its controls, interface,
pet and armour sets), built for ArkOS with a steady 30 fps. Licence: GPL-3.0 (LICENSE, THIRD_PARTY_NOTICES.txt).

Torchlight Rekindled is made by GreenSwampDweller and its contributors:
  https://github.com/GreenSwampDweller/torchlight-rekindled - all the credit for the engine goes to them.

RG353V port by retrogameworld - GitHub: https://github.com/retrogameworld/Torchlight-RG353V-Port
                                Reddit: u/evillurkz

Everything is included except the game itself: you need your own copy of Torchlight for the Xbox 360.

INSTALL
  1. Unzip the release into your ports folder (roms/ports, or roms2/ports with two SD cards):
     Torchlight.sh, this "torchlight" folder and images/Torchlight.png.
  2. Put Torchlight from your Xbox 360 dump into torchlight/xbox360/: its 58410A7E folder, or just the one
     big file (about 200 MB) inside it, from Content/0000000000000000/58410A7E/000D0000/ on the Xbox 360's
     hard drive or USB stick. Names don't matter.
     (Already have pak.zip and music/ taken out of it? Copy those into this folder instead.)
  3. Restart EmulationStation (or update the game list) and start Ports > Torchlight.

  The first start takes pak.zip and the music out of your package (every block checked), checks them and sets
  them up (about a minute, shown on screen); afterwards the xbox360 folder can be deleted. It draws the
  RG353V's button letters and the RG353V itself (in How To Play) into your pak.zip. The five files it changes
  are kept as they were in setup/original.zip. After that the game starts straight away. It runs the setup
  again by itself if you copy in a different pak.zip.

UPDATING
  With Wi-Fi on, hold L1 while starting Ports > Torchlight: it checks GitHub for a newer version and installs
  it. Your pak.zip, music, saves (save/) and settings (config.txt) stay.

CONTROLS (the game's letters are the RG353V's printed ones: A right, B bottom, X top, Y left)
  Left stick / D-pad   move                         A   interact / pick up, accept
  X                    attack                       B   skill (back in menus)
  Y                    skill                        L2 / R2   skills
  L1 / R1              drink a health / mana potion
  Right stick          zoom the camera              R3  automap
  D-pad up / down      the pet's stance / send the pet to town
  Select               inventory and the other menus
  Start                options menu
  L3                   show / hide the frame rate
  Select + Start       quit (hold half a second; the game saves on the way)
  Skills are put on the buttons in the Skills menu. The main menu's Help & Controls shows them too.
  Names (a new character) are typed on an on-screen keyboard (A types, X deletes, Y abc, Start done, B cancel).
  Load Character: Y deletes the selected hero, then A confirms. The volume buttons show a volume bar.

SETTINGS (config.txt; the defaults are in config.default.txt)
  render_scale=0.8   the 3D world at 80% of the screen, the HUD and text sharp at 640 x 480
  scene_msaa=4       anti-aliasing of the 3D world
  frame_lock=30      30 fps, every frame shown for two screen refreshes (even pacing)
  particles=0.6      fewer particles than the PC game
  cpu_max=1800       the CPU limit while it runs (1800 MHz keeps it below the heat throttling)
  fps=1              the frame-rate counter from the start (L3 toggles it)

TROUBLESHOOTING
  "Your Torchlight game files are missing": no Torchlight package in torchlight/xbox360/ (the 200 MB file from
     58410A7E/000D0000/) and no pak.zip in ports/torchlight itself.
  "couldn't be read": the package is damaged (a block failed its check): copy it again from your dump.
  "not the Xbox 360 release's pak.zip": this port needs the Xbox 360 version's archive (a PC Pak.zip has no
     console interface).
  Black screen, back to the menu: look at log.txt in this folder.
