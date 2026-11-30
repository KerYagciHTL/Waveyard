import { useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef, useState } from 'react';

import {
    ACTIVE_STATUSES,
    useWaveyardPlaylistImport,
    waveyardFetch,
} from '/@/renderer/features/waveyard/api';
import { useWaveyardText } from '/@/renderer/features/waveyard/i18n';
import { Button } from '/@/shared/components/button/button';
import { Icon } from '/@/shared/components/icon/icon';
import { toast } from '/@/shared/components/toast/toast';
import { Tooltip } from '/@/shared/components/tooltip/tooltip';

/** Shown on playlists that came from a Waveyard import: re-fetches the source playlist. */
export const WaveyardPlaylistRefreshButton = ({ playlistId }: { playlistId: string }) => {
    const { dict, format } = useWaveyardText();
    const queryClient = useQueryClient();
    const { data, refetch } = useWaveyardPlaylistImport(playlistId);
    const [starting, setStarting] = useState(false);
    const job = data?.import;
    const running = Boolean(job && ACTIVE_STATUSES.includes(job.status));

    // When a running refresh finishes, reload the playlist's song list.
    const wasRunning = useRef(false);
    useEffect(() => {
        if (wasRunning.current && !running) {
            queryClient.invalidateQueries();
        }
        wasRunning.current = running;
    }, [queryClient, running]);

    if (!job) return null;

    const handleClick = async () => {
        setStarting(true);
        try {
            await waveyardFetch(`/imports/${job.id}/refresh`, { method: 'POST' });
            toast.info({ message: dict.refreshStarted });
            await refetch();
        } catch (error) {
            toast.error({ message: (error as Error).message });
        } finally {
            setStarting(false);
        }
    };

    const label = running
        ? `${dict.status[job.status]} · ${format(dict.tracks, { done: job.done, total: job.total })}`
        : dict.refresh;

    return (
        <Tooltip label={dict.refreshHint} openDelay={400}>
            <Button
                disabled={running}
                leftSection={<Icon animate={running ? 'spin' : undefined} icon="refresh" />}
                loading={starting}
                onClick={handleClick}
                radius="xl"
                size="compact-md"
                variant="default"
            >
                {label}
            </Button>
        </Tooltip>
    );
};
