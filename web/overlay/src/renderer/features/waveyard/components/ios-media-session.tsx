import { useEffect } from 'react';

import { isIOS } from '/@/renderer/features/waveyard/components/preferences-sync';
import { useAuthStore } from '/@/renderer/store';

// Remember every Media Session action handler the player registers, so they can be registered
// again once the audible element has become "Now Playing": iOS ignores handlers registered before
// that and falls back to +-10s buttons without working seek. Installed at module load, before
// the player mounts. The +-10s handlers are dropped so iOS shows previous/next track instead.
const handlers = new Map<MediaSessionAction, MediaSessionActionHandler | null>();
const IOS_SKIPPED: MediaSessionAction[] = ['seekbackward', 'seekforward'];
const session = typeof navigator !== 'undefined' && isIOS() ? navigator.mediaSession : undefined;
const originalSetActionHandler = session?.setActionHandler.bind(session);

if (session && originalSetActionHandler) {
    session.setActionHandler = (action, handler) => {
        handlers.set(action, handler);
        try {
            originalSetActionHandler(action, IOS_SKIPPED.includes(action) ? null : handler);
        } catch {
            // action not supported by this browser
        }
    };
}

const reRegisterHandlers = () => {
    if (!session || !originalSetActionHandler) return;
    handlers.forEach((handler, action) => {
        try {
            originalSetActionHandler(action, null);
            originalSetActionHandler(action, IOS_SKIPPED.includes(action) ? null : handler);
        } catch {
            // ignore
        }
    });
    // Re-assigning the metadata makes iOS rebuild the Now Playing card for the current element.
    const meta = session.metadata;
    if (meta) {
        session.metadata = new MediaMetadata({
            album: meta.album,
            artist: meta.artist,
            artwork: [...meta.artwork],
            title: meta.title,
        });
    }
};

/**
 * iOS lock screen / home screen fixes.
 *
 * - The Media Session playbackState stays "paused" on iOS even while audio plays, so the lock
 *   screen shows a play button and a frozen 0:00. Here the state is derived from the <audio>
 *   elements themselves, synchronously inside their events (timers freeze while locked).
 * - iOS prefers the +-10s seek buttons over previous/next track; remove them so the lock screen
 *   shows track skip buttons like a normal music app.
 *
 * It also sends a few diagnostic lines to the server (temporary, see /waveyard/api/debug/ios).
 */
export const WaveyardIOSMediaSession = () => {
    useEffect(() => {
        if (!session) return undefined;

        const send = (line: string) => {
            const server = useAuthStore.getState().currentServer;
            if (!server?.ndCredential) return;
            fetch(`${server.url.replace(/\/+$/, '')}/waveyard/api/debug/ios`, {
                body: JSON.stringify({ lines: [`${new Date().toISOString()} ${line}`] }),
                headers: {
                    'Content-Type': 'application/json',
                    'x-nd-authorization': `Bearer ${server.ndCredential}`,
                },
                keepalive: true,
                method: 'POST',
            }).catch(() => {});
        };

        const audios = () => Array.from(document.querySelectorAll('audio'));
        const anyPlaying = () => audios().some((el) => !el.paused && !el.ended);

        // Watch who writes playbackState (diagnostics) and keep a handle on the real setter.
        const proto = Object.getPrototypeOf(session);
        const descriptor = Object.getOwnPropertyDescriptor(proto, 'playbackState');
        const setReal = (value: MediaSessionPlaybackState) => descriptor?.set?.call(session, value);
        if (descriptor?.set && descriptor.get) {
            Object.defineProperty(session, 'playbackState', {
                configurable: true,
                get: () => descriptor.get!.call(session),
                set: (value: MediaSessionPlaybackState) => {
                    const actual: MediaSessionPlaybackState = anyPlaying() ? 'playing' : 'paused';
                    if (value !== actual) {
                        send(
                            `app wrote playbackState=${value} but audio is ${actual}; using ${actual}`,
                        );
                    }
                    setReal(actual);
                },
            });
        }

        // iOS attaches the lock screen card to an idle element once that element has fully
        // buffered the next song (0:00, "paused"). So the idle element only loads metadata, and
        // switches to full buffering in the last seconds of the current song so the hand-over
        // stays gapless (a silent gap while locked can get the page frozen by iOS).
        const PRELOAD_AHEAD_SECONDS = 20;
        const describe = () =>
            audios()
                .map((el, i) => {
                    const src = el.currentSrc.startsWith('data:')
                        ? 'EMPTY'
                        : (el.currentSrc.match(/id=([^&]+)/)?.[1]?.slice(0, 6) ?? '-');
                    return `a${i}[${src} ${el.paused ? 'paused' : 'PLAY'} t=${el.currentTime.toFixed(0)}/${Number.isFinite(el.duration) ? el.duration.toFixed(0) : '-'} rs=${el.readyState} pre=${el.preload}]`;
                })
                .join(' ');
        const log = (what: string, target?: EventTarget | null) =>
            send(
                `${what}@a${audios().indexOf(target as HTMLAudioElement)} ms=${session.playbackState} title=${session.metadata?.title ?? '-'} | ${describe()}`,
            );

        const idleOnly = (except?: HTMLMediaElement) => {
            audios().forEach((el) => {
                if (el !== except && el.paused) el.preload = 'metadata';
            });
        };

        const onPlay = (e: Event) => {
            const target = e.target as HTMLMediaElement;
            target.preload = 'auto';
            setReal('playing');
            if (e.type === 'playing') {
                idleOnly(target);
                reRegisterHandlers();
                log('playing', target);
            }
        };
        const onStop = (e: Event) => {
            const target = e.target as HTMLMediaElement;
            // During a gapless hand-over the old element pauses before the new one plays.
            setReal(anyPlaying() ? 'playing' : 'paused');
            if (anyPlaying()) target.preload = 'metadata';
            log(e.type, target);
        };
        let preloadedFor: HTMLMediaElement | null = null;
        const onTimeUpdate = (e: Event) => {
            const target = e.target as HTMLMediaElement;
            if (target.paused || !Number.isFinite(target.duration)) return;
            const remaining = target.duration - target.currentTime;
            if (remaining > PRELOAD_AHEAD_SECONDS) {
                if (preloadedFor === target) preloadedFor = null;
                return;
            }
            if (preloadedFor === target) return;
            preloadedFor = target;
            audios().forEach((el) => {
                if (el !== target && el.paused) el.preload = 'auto';
            });
            log('preload-next', target);
        };
        const onLoadStart = (e: Event) => {
            const target = e.target as HTMLMediaElement;
            if (target.paused && anyPlaying()) target.preload = 'metadata';
            log('loadstart', target);
        };

        document.addEventListener('play', onPlay, true);
        document.addEventListener('playing', onPlay, true);
        document.addEventListener('pause', onStop, true);
        document.addEventListener('ended', onStop, true);
        document.addEventListener('timeupdate', onTimeUpdate, true);
        document.addEventListener('loadstart', onLoadStart, true);
        idleOnly();
        log('fix active (preload v1)');

        return () => {
            document.removeEventListener('play', onPlay, true);
            document.removeEventListener('playing', onPlay, true);
            document.removeEventListener('pause', onStop, true);
            document.removeEventListener('ended', onStop, true);
            document.removeEventListener('timeupdate', onTimeUpdate, true);
            document.removeEventListener('loadstart', onLoadStart, true);
            delete (session as unknown as Record<string, unknown>).playbackState;
        };
    }, []);

    return null;
};
