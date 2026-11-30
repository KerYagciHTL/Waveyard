import { useEffect } from 'react';

import { useAuthStore } from '/@/renderer/store';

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
        const session = navigator.mediaSession;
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

        const dropSeekButtons = () => {
            try {
                session.setActionHandler('seekbackward', null);
                session.setActionHandler('seekforward', null);
            } catch {
                // not supported
            }
        };

        const onPlay = () => {
            setReal('playing');
            dropSeekButtons();
        };
        const onStop = () => {
            // During a gapless hand-over the old element pauses before the new one plays.
            setReal(anyPlaying() ? 'playing' : 'paused');
        };

        document.addEventListener('play', onPlay, true);
        document.addEventListener('playing', onPlay, true);
        document.addEventListener('pause', onStop, true);
        document.addEventListener('ended', onStop, true);
        dropSeekButtons();
        send(`fix active, playbackState=${session.playbackState}, playing=${anyPlaying()}`);

        return () => {
            document.removeEventListener('play', onPlay, true);
            document.removeEventListener('playing', onPlay, true);
            document.removeEventListener('pause', onStop, true);
            document.removeEventListener('ended', onStop, true);
            delete (session as unknown as Record<string, unknown>).playbackState;
        };
    }, []);

    return null;
};
