import os, sys, time, json, shutil, subprocess, traceback, hashlib
from pathlib import Path

SHARD = os.environ['SHARD']
START_MS = int(os.environ['START_MS'])
FRAMES = int(os.environ['FRAMES'])
WARMUP_FRAMES = int(os.environ.get('WARMUP_FRAMES', '0'))
BASE = Path.cwd()
CLIENT = BASE / 'bin/horizon-client'
CTL = BASE / 'bin/horizon-ctl'
RES = BASE / 'resources'
OUT = BASE / 'out'
OUT.mkdir(exist_ok=True)
SOCK = Path(f'/tmp/hz_ctl_{SHARD}.sock')
EXPORT_NAME = f'shard_{SHARD}'
ATTEMPTS = 3

def log(*a, **k):
    print(*a, flush=True)

def run(cmd, timeout=None, env=None, check=False, cwd=None):
    log('$', cmd if isinstance(cmd, str) else ' '.join(map(str, cmd)), flush=True)
    r = subprocess.run(cmd, shell=isinstance(cmd, str), capture_output=True, text=True, timeout=timeout, env=env, cwd=cwd)
    out = (r.stdout or '') + (r.stderr or '')
    if out:
        log(out[:5000])
    log(f'[exit {r.returncode}]', flush=True)
    if check and r.returncode != 0:
        raise RuntimeError(f'command failed: {cmd}')
    return r

def setup_game_dir(attempt):
    game = BASE / f'game_{SHARD}_{attempt}'
    home = BASE / f'home_{SHARD}_{attempt}'
    if game.exists(): shutil.rmtree(game)
    if home.exists(): shutil.rmtree(home)
    for d in [game/'recordings', game/'shaderpacks', game/'horizon-mods', home/'xdg']:
        d.mkdir(parents=True, exist_ok=True)
    shutil.copy2(BASE / 'input/recording_2026-12-29_scenes24_fov70.mcpr', game/'recordings/scenes24_fov70.mcpr')
    shutil.copy2(BASE / 'shaderpacks/ComplementaryReimagined_r5.10.1_nomb.zip', game/'shaderpacks/ComplementaryReimagined_r5.10.1_nomb.zip')
    sp_txt = BASE / 'shaderpacks/ComplementaryReimagined_r5.10.1_nomb.zip.txt'
    if sp_txt.exists():
        shutil.copy2(sp_txt, game/'shaderpacks/ComplementaryReimagined_r5.10.1.zip.txt')
    shutil.copy2(BASE / 'render_assets/replay_studio.hmod', game/'horizon-mods/replay_studio.hmod')
    for name in ['horizon-player.txt','horizon-mods.txt','options.txt','horizon-extras.txt','horizon-graphics.txt','horizon-graphics-api.txt']:
        shutil.copy2(BASE / 'render_assets/configs_local_comp' / name, game / name)
    ff = shutil.which('ffmpeg') or '/usr/bin/ffmpeg'
    (game/'horizon-export.txt').write_text(f'encoder={ff}\nencoder_args=-c:v libx264 -preset medium -crf 14 -pix_fmt yuv420p\ncontainer=mp4\n')
    return game, home

def ctl(*args, timeout=60):
    cmd = [str(CTL), '--socket', str(SOCK), '--timeout', str(timeout)] + [str(a) for a in args]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 20)
        return r.returncode, ((r.stdout or '') + (r.stderr or '')).strip()
    except Exception as e:
        return -1, str(e)

def parse_json(txt):
    try:
        return json.loads(txt)
    except Exception:
        # sometimes trailing text; try last json object
        i = txt.find('{')
        if i >= 0:
            try: return json.loads(txt[i:])
            except Exception: pass
    return None

def is_playing(st):
    return ('"screen": "playing"' in st) or ('"screen":"playing"' in st)

def attempt(attempt_no):
    game, home = setup_game_dir(attempt_no)
    logf_path = OUT / f'client_{SHARD}.log'
    logf = open(logf_path, 'w')
    proc = None
    env = os.environ.copy()
    env.update({
        'XDG_RUNTIME_DIR': str(home/'xdg'),
        'HOME': str(home),
        'SDL_OPENGL_FORCE_SRGB_FRAMEBUFFER': '0',
        'LIBGL_ALWAYS_SOFTWARE': '1',
    })
    try:
        launch = [str(CLIENT), '--resources', str(RES), '--game-dir', str(game),
                  '--home', str(home), '--width', '1920', '--height', '1080',
                  '--developer-single-player', '--offscreen', '--control', '--control-socket', str(SOCK)]
        log('launching:', ' '.join(launch), flush=True)
        proc = subprocess.Popen(launch, stdout=logf, stderr=subprocess.STDOUT, env=env, start_new_session=True)
        ready = False
        for n in range(1, 301):
            rc, out = ctl('hello', timeout=5)
            if rc == 0 and 'error' not in out.lower():
                log(f'control ready after {n}s: {out[:200]}')
                ready = True
                break
            if proc.poll() is not None:
                log('client exited early rc=', proc.returncode)
                break
            time.sleep(1)
        if not ready:
            raise RuntimeError('client control socket did not become ready')
        rc, out = ctl('open', 'TestWorld', '12345', 'creative', timeout=120)
        log('open rc', rc, out[:800])
        if rc != 0:
            raise RuntimeError('open world failed: ' + out[:500])
        rc, out = ctl('wait-ready', timeout=360)
        log('wait-ready rc', rc, out[:800])
        wd = parse_json(out) or {}
        if rc != 0 or wd.get('error'):
            raise RuntimeError('wait-ready failed: ' + out[:500])
        time.sleep(2)
        rc, st = ctl('status', timeout=30)
        log('status pre-replay:', st[:800])
        rc, out = ctl('command', 'replaystudio replay open scenes24_fov70', timeout=180)
        log('replay open rc', rc, out[:1200])
        if rc != 0:
            raise RuntimeError('replay open failed: ' + out[:500])
        time.sleep(8)
        rc, st = ctl('status', timeout=30)
        log('status after replay open:', st[:800])
        rc, out = ctl('command', 'replaystudio replay pause', timeout=30)
        log('replay pause ->', rc, out[:300])
        rc, out = ctl('studio', 'replay', 'status', timeout=30)
        log('native replay status after pause:', rc, out[:400])
        rc, out = ctl('command', 'replaystudio replay status', timeout=30)
        log('mod replay status after pause:', rc, out[:300])
        for cmd in ['replaystudio freecam on', 'replaystudio path lock']:
            rc, out = ctl('command', cmd, timeout=60)
            log(cmd, '->', rc, out[:500])
        rc, out = ctl('key', 'p', 'tap', timeout=30)
        log('key p ->', rc, out[:300])
        warmup_ms = round(WARMUP_FRAMES * 1000.0 / 60.0)
        seek_ms = START_MS - warmup_ms
        export_frames = FRAMES + WARMUP_FRAMES
        if seek_ms < 0:
            raise RuntimeError(f'negative seek_ms {seek_ms}')
        rc, out = ctl('command', f'replaystudio replay seek {seek_ms}', timeout=120)
        log(f'seek {seek_ms} (target {START_MS}, warmup {WARMUP_FRAMES}f={warmup_ms}ms) ->', rc, out[:500])
        if rc != 0:
            raise RuntimeError('replay seek failed: ' + out[:500])
        time.sleep(5)
        rc, scr = ctl('screen', timeout=30)
        log('screen:', scr[:400])
        if not is_playing(scr):
            rc, out = ctl('key', 'p', 'tap', timeout=30)
            log('key p retry ->', rc, out[:300])
            time.sleep(4)
            rc, scr = ctl('screen', timeout=30)
            log('screen retry:', scr[:400])
        if not is_playing(scr):
            raise RuntimeError('screen is not playing: ' + scr[:400])
        # wait for replay state/chunks to load
        prev_chunks = -1; stable = 0; last_st = ''
        for n in range(1, 121):
            rc, st = ctl('status', timeout=30)
            last_st = st
            d = parse_json(st) or {}
            chunks = d.get('chunks') or 0
            fps = d.get('fps') or 0
            if n % 5 == 1 or n <= 5:
                log(f'load wait {n*2}s chunks={chunks} fps={fps} screen={d.get("screen")}')
            if chunks == prev_chunks and chunks > 50:
                stable += 1
            else:
                stable = 0
            prev_chunks = chunks
            if stable >= 3 and n >= 5:
                break
            time.sleep(2)
        log('status pre-export:', last_st[:800])
        rc, nst = ctl('studio', 'replay', 'status', timeout=30)
        log('native replay status pre-export:', rc, nst[:400])
        rj = parse_json(nst) or {}
        if rj.get('position_ms') != seek_ms:
            raise RuntimeError(f'replay position drift: expected {seek_ms}, got {nst[:300]}')
        if not rj.get('paused'):
            log('WARN: replay not paused pre-export:', nst[:300])
        if proc.poll() is not None:
            raise RuntimeError('client exited before export')
        exp_dir = game/'exports'/EXPORT_NAME
        if exp_dir.exists(): shutil.rmtree(exp_dir)
        exp_args = ['export', 'start', EXPORT_NAME, '--size', '1920x1080', '--fps', '60',
                    '--format', 'encoder', '--frames', str(export_frames)]
        if os.environ.get('SETTLE') != '1':
            exp_args.append('--no-settle')
        rc, out = ctl(*exp_args, timeout=120)
        log('export start rc', rc, out[:800])
        if rc != 0 or ('"active":true' not in out.replace(' ', '') and '"active": true' not in out.replace(' ', '') and '"ok":true' not in out.replace(' ', '')):
            raise RuntimeError('export start failed: ' + out[:600])
        t0 = time.time(); last_log = 0; final_st = None
        while time.time() - t0 < 2400:
            time.sleep(5)
            rc, st = ctl('export', 'status', timeout=30)
            if rc != 0:
                if proc.poll() is not None:
                    raise RuntimeError('client exited during export rc=' + str(proc.returncode))
                continue
            d = parse_json(st) or {}
            written = d.get('frames_written') or 0
            if time.time() - t0 - last_log >= 30:
                last_log = time.time() - t0
                rrc, rst = ctl('studio', 'replay', 'status', timeout=30)
                rj2 = parse_json(rst) or {}
                log(f'export t+{time.time()-t0:.0f}s written={written}/{export_frames} state={d.get("state")} active={d.get("active")} rpos={rj2.get("position_ms")} rfin={rj2.get("finished")}')
            if d.get('active') is False or d.get('state') in ('finished','failed','stopped','cancelled'):
                final_st = d
                log('export done:', st[:600])
                break
        if final_st is None:
            raise RuntimeError('export timed out')
        if final_st.get('state') == 'failed':
            raise RuntimeError('export state failed: ' + json.dumps(final_st)[:600])
        rc, nst = ctl('studio', 'replay', 'status', timeout=30)
        log('native replay status post-export:', rc, nst[:400])
        expect_frames = min(export_frames, max(0, (129411 - seek_ms) * 60 // 1000 + 1))
        if (final_st.get('frames_written') or 0) != expect_frames:
            log(f'WARN frames_written {final_st.get("frames_written")} != expected {expect_frames}')
        # wait for video file to appear and stabilize
        vpath = exp_dir/'video.mp4'
        for _ in range(30):
            if vpath.exists() and vpath.stat().st_size > 0:
                break
            time.sleep(1)
        if not vpath.exists():
            raise RuntimeError('video.mp4 missing')
        time.sleep(2)
        dst = OUT/f'segment_{SHARD}.mp4'
        if WARMUP_FRAMES > 0:
            # Drop warm-up pre-roll frames and frame-accurately encode the clean segment.
            ff = shutil.which('ffmpeg') or '/usr/bin/ffmpeg'
            raw_copy = OUT/f'raw_{SHARD}.mp4'
            shutil.copy2(vpath, raw_copy)
            trim_cmd = [ff, '-y', '-v', 'error', '-i', str(raw_copy),
                        '-vf', f'trim=start_frame={WARMUP_FRAMES},setpts=PTS-STARTPTS',
                        '-frames:v', str(FRAMES), '-an',
                        '-c:v', 'libx264', '-preset', 'medium', '-crf', '14', '-pix_fmt', 'yuv420p',
                        '-r', '60', '-movflags', '+faststart', str(dst)]
            tr = run(trim_cmd, timeout=600)
            if tr.returncode != 0 or not dst.exists():
                raise RuntimeError('trim re-encode failed')
            raw_copy.unlink(missing_ok=True)
            log(f'trimmed {WARMUP_FRAMES} warmup frames -> {FRAMES} frames')
        else:
            shutil.copy2(vpath, dst)
        for src, prefix in [(exp_dir/'export.json', 'export'), (exp_dir/'encoder.log', 'encoder')]:
            if src.exists():
                shutil.copy2(src, OUT/f'{prefix}_{SHARD}.json' if prefix == 'export' else OUT/f'{prefix}_{SHARD}.log')
        meta = {'shard': SHARD, 'start_ms': START_MS, 'seek_ms': seek_ms, 'frames': FRAMES, 'warmup_frames': WARMUP_FRAMES, 'export_frames': export_frames}
        (OUT/f'meta_{SHARD}.json').write_text(json.dumps(meta, indent=2))
        log('segment copied:', dst.stat().st_size, 'bytes', meta)
        r = run(['ffprobe','-v','error','-show_entries','stream=codec_name,width,height,r_frame_rate,nb_frames,pix_fmt:format=duration,size','-of','json',str(dst)], timeout=60)
        log('ffprobe:', (r.stdout or '')[:800])
        if proc is not None and proc.poll() is None:
            ctl('quit', timeout=30)
            try: proc.wait(timeout=20)
            except Exception: proc.kill()
        logf.close()
        return True
    except Exception:
        log(f'ATTEMPT {attempt_no} FAILED:\n' + traceback.format_exc())
        try:
            if proc is not None and proc.poll() is None:
                ctl('quit', timeout=15)
                try: proc.wait(timeout=10)
                except Exception: proc.kill()
        except Exception: pass
        try: logf.close()
        except Exception: pass
        try:
            log('CLIENT LOG TAIL:\n' + '\n'.join(logf_path.read_text(errors='replace').splitlines()[-80:]))
        except Exception: pass
        return False

for a in range(1, ATTEMPTS+1):
    log(f'=== SHARD {SHARD} START_MS={START_MS} FRAMES={FRAMES} ATTEMPT {a} ===')
    if attempt(a):
        log('=== SHARD DONE ===')
        sys.exit(0)
    time.sleep(5)
log('=== SHARD FAILED ALL ATTEMPTS ===')
sys.exit(1)