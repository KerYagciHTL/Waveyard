import { useEffect } from 'react';

import { useAuthStore } from '/@/renderer/store';

/**
 * Temporary iOS diagnostics: logs the state of every <audio> element and the Media Session on
 * each media event and sends it to the server right away (no timers, they freeze when locked).
 */
export const WaveyardIOSMediaSession = () => {
    useEffect(() => {
        const send = (line: string) => {
            const server = useAuthStore.getState().currentServer;
            if (!server?.ndCredential) return;
            fetch(`${server.url.replace(/\/+$/, '')}/waveyard/api/debug/ios`, {
                body: JSON.stringify({ lines: [line] }),
                headers: {
                    'Content-Type': 'application/json',
                    'x-nd-authorization': `Bearer ${server.ndCredential}`,
                },
                keepalive: true,
                method: 'POST',
            }).catch(() => {});
        };

        const describe = () =>
            Array.from(document.querySelectorAll('audio'))
                .map((el, i) => {
                    const src = el.currentSrc.startsWith('data:')
                        ? 'EMPTY'
                        : (el.currentSrc.match(/id=([^&]+)/)?.[1] ?? el.currentSrc.slice(-24));
                    return `a${i}[${src} paused=${el.paused} t=${el.currentTime.toFixed(1)}/${el.duration.toFixed(0)} rs=${el.readyState} vol=${el.volume} muted=${el.muted}]`;
                })
                .join(' ');

        const onEvent = (e: Event) => {
            const target = e.target as HTMLMediaElement;
            const index = Array.from(document.querySelectorAll('audio')).indexOf(
                target as HTMLAudioElement,
            );
            send(
                `${new Date().toISOString()} ${e.type}@a${index} vis=${document.visibilityState} ms=${navigator.mediaSession?.playbackState} title=${navigator.mediaSession?.metadata?.title ?? '-'} | ${describe()}`,
            );
        };

        const events = [
            'play',
            'playing',
            'pause',
            'ended',
            'seeking',
            'seeked',
            'emptied',
            'loadstart',
            'stalled',
            'waiting',
        ];
        events.forEach((name) => document.addEventListener(name, onEvent, true));
        const onVisibility = () =>
            send(
                `${new Date().toISOString()} visibility=${document.visibilityState} | ${describe()}`,
            );
        document.addEventListener('visibilitychange', onVisibility);
        send(`${new Date().toISOString()} start ua=${navigator.userAgent} | ${describe()}`);

        return () => {
            events.forEach((name) => document.removeEventListener(name, onEvent, true));
            document.removeEventListener('visibilitychange', onVisibility);
        };
    }, []);

    return null;
};
