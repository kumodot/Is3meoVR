# SilVRCine

**SilVRCine** (the silver screen in VR): a virtual cinema for Meta Quest 3, with a custom 3D theater and screen light spill (the movie lights up the room). Stremio is the first media source; local files and LAN sources come later.

This repo also hosts the **Dev Launcher** on GitHub Pages: open it in the Quest Browser and tap any build to test it in VR.

## Builds

| Build | Version | What it is |
|---|---|---|
| SilVRCine | 0.23.0 | Wrist watch with a control panel, as a separate module (`silvrcine/modules/wrist_watch_v0.1.0.js`) |
| SilVRCine | 0.22.1 | Light seats far away (seat_kit_low.glb), baked shadows under the seats |
| SilVRCine | 0.22.0 | Recenter to where you look (also lying down), baked aisle light, graphics presets, low audience models far away |
| SilVRCine Bridge | 0.11.7 | 3D episodes, home network only (on by default, Settings). Stream Sender 0.9.10 |
| Direct Play Test | 0.1.0 | Separate test page: plays a PC video file on the Quest without screen capture |
| SilVRCine | 0.21.1 | Audience colors per part (skin, jumpsuit, striped / plain shirt, hair, cap on half, orange gloves) |
| SilVRCine | 0.21.0 | Audience: instanced low-poly people in random seats, a few heads look around, empty seats near you |
| SilVRCine Bridge | 0.11.6 | Opens Stream Sender 0.9.9: the Controls drawing shows the Loco extras in the Master grip layer |
| SilVRCine | 0.20.4 | Master grip = Loco hand player extras (subs, aspect, next, mute), loading card when opening apps |
| SilVRCine Bridge | 0.11.5 | Grayjay support: window match by title + program, per app "Laser = mouse" option (Stream Sender 0.9.8) |
| SilVRCine | 0.20.3 | "Laser = mouse" apps: no grip = laser is the mouse, trigger click, stick scroll |
| SilVRCine | 0.20.2 | Loading card on the curved screen, blue light in the Library, sliding Library pages, stream watchdog |
| SilVRCine Bridge | 0.11.4 | Store / web apps (Netflix): shell:AppsFolder path + window title; never closes the browser. Stream Sender 0.9.7: Controls tab with the controller drawing per state (Master grip, Loco grip, no grip, menu, Library) |
| SilVRCine | 0.20.1 | Loco X / Y labels match what they do |
| SilVRCine Bridge | 0.11.3 | Opens Stream Sender 0.9.6: Controls tab (player keys per app + VR controls reference), Netflix profile |
| SilVRCine | 0.20.0 | Tuning defaults, smoother film frames + refresh rate, loading cover, library swipe + 3D tab + auto pause, player page (subs, aspect), turn while walking |
| SilVRCine Bridge | 0.11.2 | Reports when the player is fullscreen (Stream Sender 0.9.5) |
| SilVRCine | 0.19.0 | Performance: aisle glow pools / real / off, zones 2x2 + 3x2, normal map distance fade, seat LOD (seat_kit_low.glb) |
| SilVRCine | 0.18.7 | cubelights_NN markers too; new custom room with 20 light markers |
| SilVRCine | 0.18.6 | Light markers steplights_NN / AisleLight (empties or small hidden meshes), up to 24 |
| SilVRCine | 0.18.5 | Aisle lights per row of step lights, or on AisleLight empties |
| SilVRCine | 0.18.4 | Tuning (debug) panel + VR page, Save to PC; aisle lights, Model bump, Ambient up to 2 |
| SilVRCine Bridge | 0.11.1 | Saves tuning from the Quest to tuning/silvrcine_tuning_latest.json |
| SilVRCine | 0.18.2 | One-file seat kit (seat_kit.glb: seat + armrest, armrest auto-centered in X) |
| SilVRCine | 0.18.1 | Screen light follows normal maps + roughness of GLB models (room, seats) |
| SilVRCine | 0.18.0 | Controls follow the app in front on the PC, masking kept with the custom room, Room smoothing, readable grey labels |
| SilVRCine Bridge | 0.11.0 | Renamed from Is3meo Bridge (config copied over), tells the Quest which app is in front (Stream Sender 0.9.4) |
| SilVRCine | 0.17.2 | New seat kit (seat_ms.glb + armrest_ms.glb) and custom room (cinema_custom.glb) |
| SilVRCine | 0.17.1 | Renamed from SilVR, now in `silvrcine/` |
| Light Spill Lab | 0.16.5 | Custom room model (assets/cinema/cinema_room_custom.glb), full room export |
| Light Spill Lab | 0.16.4 | Menu pulled back toward the wrist |
| Light Spill Lab | 0.16.3 | 3D SBS / OU playback + 3D badge, Apps launcher tab, full-screen library |
| Is3meo Bridge | 0.10.6 | Apps in the library, 3D type from the file name, app poster images (Stream Sender 0.9.3) |
| Light Spill Lab | 0.16.2 | Menu on the Loco hand driven by its stick, interact pointer (grip + trigger hold, A = click), double B = Esc |
| Is3meo Bridge | 0.10.5 | Hides the browser's "sharing your screen" bar automatically |
| Is3meo Bridge | 0.10.4 | Opens Stream Sender 0.9.2 |
| Stream Sender | 0.9.2 | Shows the Bridge version next to its own |
| Light Spill Lab | 0.16.1 | Wider gaze cone, grey labels until grip, walk where you look |
| Is3meo Bridge | 0.10.3 | Fullscreen guard: the player can't drop to the desktop by accident |
| Light Spill Lab | 0.16.0 | New control scheme: Master / Loco roles, grip to activate, gaze labels, B = back, B hold = Library |
| Is3meo Bridge | 0.10.2 | Opening a media app closes the other one |
| Is3meo Bridge | 0.10.1 | Built-in TMDB key: posters with no setup |
| Stream Sender | 0.9.1 | TMDB key now optional |
| Light Spill Lab | 0.15.0 | Poster library with backdrops, series + episodes |
| Is3meo Bridge | 0.10.0 | TMDB / fanart.tv artwork, show + episode parsing |
| Stream Sender | 0.9.0 | Artwork settings |
| Light Spill Lab | 0.14.0 | Media library panel (hold Y), Recline for lying down |
| Is3meo Bridge | 0.9.0 | Media library: folders per category, thumbnails, play with a player |
| Stream Sender | 0.8.0 | Library + app type settings |
| Is3meo Bridge | 0.8.1 | Opens Stream Sender 0.7.1 |
| Stream Sender | 0.7.1 | Fix: 40 Mbps shows on the Stream tab |
| Is3meo Bridge | 0.8.0 | Optional: mute the VoiceMeeter speaker outputs while the Quest is linked |
| Stream Sender | 0.7.0 | PC speakers setting |
| Is3meo Bridge | 0.7.1 | Opens Stream Sender 0.6.0 |
| Stream Sender | 0.6.0 | Button Mapping on the controller blueprint with colored markers |
| Light Spill Lab | 0.13.0 | MEDIA buttons + labels from the Bridge Button Mapping |
| Is3meo Bridge | 0.7.0 | Button Mapping tab: draw-and-map the Quest buttons per app (with Stream Sender 0.5.0) |
| Stream Sender | 0.5.0 | Button Mapping tab |
| Light Spill Lab | 0.12.0 | PC app picker: asks the Bridge for its app list, profile follows the app |
| Is3meo Bridge | 0.6.0 | Settings tab: any player exe + profile + fullscreen key, audio device list |
| Stream Sender | 0.4.0 | Stream + Settings tabs, app list for the Quest |
| Light Spill Lab | 0.11.0 | Labels on every button, ALT L + ALT R, MEDIA select, screen filter option |
| Is3meo Bridge | 0.5.0 | Maximized is not fullscreen: sends F11 when needed |
| Light Spill Lab | 0.10.0 | Laser only when needed, gaze-lit controllers, fixed label lines + swap, open player from VR, sharper screen, VR resolution |
| Is3meo Bridge | 0.4.0 | Opens the real stremio.exe (not the runtime), brings the player to front + fullscreen |
| Light Spill Lab | 0.9.1 | Labels flat on the controller face, lit controllers |
| Light Spill Lab | 0.9.0 | Per-button labels, FLY / MEDIA / PC colors, smaller EXIT, door with panic bar, stereo |
| Stream Sender | 0.3.0 | Audio from a recording device, stereo Opus |
| Is3meo Bridge | 0.3.0 | Auto-select "Screen 1" (fixes the share picker), VoiceMeeter audio, single instance |
| Light Spill Lab | 0.8.0 | Control modes + ALT layer, controller hints, player profiles, saved settings, favorite seats, EXIT sign |
| Is3meo Bridge | 0.2.0 | Edge by default, key combos for profiles, cursor park, auto-open the player, start from the Quest |
| Light Spill Lab | 0.7.0 | PC link with fixed code, laser pointer remote mouse, boost walk, new stick-click shortcuts |
| Stream Sender | 0.2.0 | PC waits with a fixed code; works with the Is3meo Bridge |
| Is3meo Bridge | 0.1.0 | Windows helper (Python + Playwright): auto share + remote mouse/keys, see `bridge/` |
| Light Spill Lab | 0.6.0 | Stand-up fix, smooth turn, hand menu, controller models, 4x3 default, modular seat kit |
| Light Spill Lab | 0.5.0 | PC stream receiver, screen size, auto aspect, custom seat GLB |
| Stream Sender | 0.1.0 | PC page that streams a tab/window/screen to the cinema (WebRTC) |
| Light Spill Lab | 0.4.0 | Curved screen with live curvature control, FPS counter |
| Light Spill Lab | 0.3.0 | In-VR menu, VR locomotion, WASD + FOV zoom, room collision, reset view, seat specular |
| Light Spill Lab | 0.2.0 | Rounded seats, lit ceiling clouds, hide UI with H |
| Light Spill Lab | 0.1.0 | First screen light spill prototype (Three.js / WebXR) |

## Run locally

Double-click `run_launcher.bat` (needs Python). It serves the repo on port 8080 and opens the launcher.

Quest over USB (developer mode + adb):

```
adb reverse tcp:8080 tcp:8080
```

Then open `http://localhost:8080/` in the Quest Browser.

## Adding a new build

1. Save it with the version in the file name, e.g. `light_spill_lab/light_spill_lab_v0.3.0.html`.
2. Add an entry at the top of `BUILDS` in `index.html`.
3. Push. GitHub Pages updates in about a minute.

## Credits

Posters and metadata from [TMDB](https://www.themoviedb.org/). This product uses the TMDB API but is not endorsed or certified by TMDB.


Marcelo Souza / Kumodot.art - 2026 // @Msouza3d

[Support Marcelo Souza](https://ko-fi.com/msouza3d)
