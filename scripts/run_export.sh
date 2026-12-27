#!/bin/bash
set +e
GAME="$1"; HOME_DIR="$2"; RES="$3"; BIN="$4"; CTL="$5"; MODE="$6"; FRAMES="$7"
mkdir -p "$GAME/recordings" "$GAME/shaderpacks" "$HOME_DIR/xdg"
cp input/recording_clean.mcpr "$GAME/recordings/input_recording.mcpr"
cp shaderpacks/ComplementaryReimagined_r5.10.1.zip* "$GAME/shaderpacks/"
cat > "$GAME/horizon-graphics.txt" <<'EOF'
preset:ultra
lodDistance:0
sky:true
fog:true
weather:true
animatedTextures:true
ditherCutoutMips:true
dynamicResolution:false
workers:4
overlay:off
resolutionScale:100
fxaa:false
taa:false
upscaling:native
shadowCache:true
rayTracing:off
graphicsApi:opengl
pickedShaderPack:ComplementaryReimagined_r5.10.1.zip
batchTranslucent:true
gpuCulling:true
parallelTick:off
terrainPipeline:mdi
EOF
cat > "$GAME/horizon-extras.txt" <<'EOF'
hideBlockParticles:false
dynamicLights:true
betterGrass:fancy
threeDSkinLayers:true
chatAnimation:true
noAi:false
agentControl:false
uiSoundReserve:false
autoReconnect:false
EOF
cat > "$GAME/options.txt" <<'EOF'
graphicsPreset:"fabulous"
particles:0
entityShadows:true
renderClouds:"true"
biomeBlendRadius:7
cutoutLeaves:true
fovEffectScale:1.0
renderDistance:12
simulationDistance:8
improvedTransparency:true
mipmapLevels:4
maxFps:60
EOF
cat > "$GAME/horizon-export.txt" <<'EOF'
encoder=ffmpeg
encoder_args=-c:v libx264 -preset medium -crf 14 -pix_fmt yuv420p
container=mp4
EOF
export XDG_RUNTIME_DIR="$HOME_DIR/xdg"
export SDL_OPENGL_FORCE_SRGB_FRAMEBUFFER=0
echo "=== LAUNCH $(date -u +%T) ==="
"$BIN" --offscreen --control --control-socket "$HOME_DIR/xdg/horizon-control.sock" --game-dir "$GAME" --home "$HOME_DIR" --resources "$RES" --width 1280 --height 720 > "$HOME_DIR/client.log" 2>&1 &
for n in $(seq 1 120); do
  st=$("$CTL" --socket "$HOME_DIR/xdg/horizon-control.sock" status 2>&1 || true)
  if ! echo "$st" | grep -q '"error"'; then echo "READY $n s"; break; fi
  sleep 1
done
echo "=== OPEN REPLAY ==="
"$CTL" command "studio replay open $GAME/recordings/input_recording.mcpr" || echo "REPLAY_OPEN_FAILED"
sleep 10
echo "=== STATUS ==="; "$CTL" --socket "$HOME_DIR/xdg/horizon-control.sock" status | head -c 300
if [ "$MODE" = "bench" ]; then
  "$CTL" export start hd_bench --size 1080x1920 --fps 60 --format encoder --frames "$FRAMES" --no-settle
  NAME=hd_bench
else
  "$CTL" export start hd_render --size 1080x1920 --fps 60 --format encoder --no-settle
  NAME=hd_render
fi
for n in $(seq 1 720); do
  sleep 20
  st=$("$CTL" export status 2>&1 || true)
  echo "$(date -u +%T) $st"
  if echo "$st" | grep -q '"active":false'; then break; fi
done
echo "=== EXPORT.JSON ==="; cat "$GAME/exports/$NAME/export.json"
mkdir -p out
cp "$GAME/exports/$NAME/video.mp4" "out/video.mp4"
echo "EXPORTDONE"
