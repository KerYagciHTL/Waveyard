import { useQueryClient } from '@tanstack/react-query';
import { FormEvent, useState } from 'react';
import { useNavigate } from 'react-router';

import styles from '../components/waveyard.module.css';

import { PageHeader } from '/@/renderer/components/page-header/page-header';
import { AnimatedPage } from '/@/renderer/features/shared/components/animated-page';
import { LibraryHeaderBar } from '/@/renderer/features/shared/components/library-header-bar';
import { PageErrorBoundary } from '/@/renderer/features/shared/components/page-error-boundary';
import {
    ACTIVE_STATUSES,
    useWaveyardImports,
    waveyardFetch,
    WaveyardImport,
} from '/@/renderer/features/waveyard/api';
import { StorageMeter } from '/@/renderer/features/waveyard/components/storage-meter';
import { useWaveyardText } from '/@/renderer/features/waveyard/i18n';
import { AppRoute } from '/@/renderer/router/routes';
import { useAuthStore } from '/@/renderer/store';
import { ActionIcon } from '/@/shared/components/action-icon/action-icon';
import { Badge } from '/@/shared/components/badge/badge';
import { Button } from '/@/shared/components/button/button';
import { Group } from '/@/shared/components/group/group';
import { Icon } from '/@/shared/components/icon/icon';
import { closeAllModals, ConfirmModal, openModal } from '/@/shared/components/modal/modal';
import { Progress } from '/@/shared/components/progress/progress';
import { ScrollArea } from '/@/shared/components/scroll-area/scroll-area';
import { Stack } from '/@/shared/components/stack/stack';
import { TextInput } from '/@/shared/components/text-input/text-input';
import { Text } from '/@/shared/components/text/text';
import { toast } from '/@/shared/components/toast/toast';

const ImportRoute = () => {
    const { dict } = useWaveyardText();
    const queryClient = useQueryClient();
    const { data } = useWaveyardImports();
    const [url, setUrl] = useState('');
    const [submitting, setSubmitting] = useState(false);

    const handleSubmit = async (e: FormEvent) => {
        e.preventDefault();
        if (!url.trim()) return;
        setSubmitting(true);
        try {
            await waveyardFetch('/imports', { body: JSON.stringify({ url }), method: 'POST' });
            setUrl('');
            toast.success({ message: dict.importStarted });
            await queryClient.invalidateQueries({ queryKey: ['waveyard'] });
        } catch (error) {
            toast.error({ message: (error as Error).message });
        } finally {
            setSubmitting(false);
        }
    };

    return (
        <AnimatedPage>
            <PageHeader>
                <LibraryHeaderBar ignoreMaxWidth>
                    <LibraryHeaderBar.Title>{dict.importTitle}</LibraryHeaderBar.Title>
                </LibraryHeaderBar>
            </PageHeader>
            <ScrollArea style={{ height: '100%' }}>
                <Stack className={styles.page} gap="lg">
                    <form onSubmit={handleSubmit}>
                        <Stack className={styles.card} gap="sm">
                            <Text isMuted size="sm">
                                {dict.importHint}
                            </Text>
                            <Group align="flex-end" gap="sm" wrap="nowrap">
                                <TextInput
                                    autoFocus
                                    inputMode="url"
                                    onChange={(e) => setUrl(e.currentTarget.value)}
                                    placeholder={dict.urlPlaceholder}
                                    style={{ flex: 1 }}
                                    value={url}
                                />
                                <Button
                                    disabled={!url.trim() || data?.storage.full}
                                    leftSection={<Icon icon="download" />}
                                    loading={submitting}
                                    type="submit"
                                    variant="filled"
                                >
                                    {dict.importButton}
                                </Button>
                            </Group>
                        </Stack>
                    </form>
                    <div className={styles.card}>
                        <StorageMeter large />
                    </div>
                    <Stack gap="sm">
                        {data && data.imports.length === 0 && (
                            <Text isMuted size="sm">
                                {dict.noImports}
                            </Text>
                        )}
                        {data?.imports.map((job) => (
                            <ImportRow job={job} key={job.id} />
                        ))}
                    </Stack>
                </Stack>
            </ScrollArea>
        </AnimatedPage>
    );
};

const ImportRow = ({ job }: { job: WaveyardImport }) => {
    const { dict, format } = useWaveyardText();
    const queryClient = useQueryClient();
    const navigate = useNavigate();
    const running = ACTIVE_STATUSES.includes(job.status);
    const percent = job.total ? (job.done / job.total) * 100 : 0;
    const statusColor =
        job.status === 'failed' || job.status === 'quota'
            ? 'red'
            : job.status === 'partial'
              ? 'orange'
              : job.status === 'done'
                ? 'green'
                : undefined;

    const refresh = async () => {
        try {
            await waveyardFetch(`/imports/${job.id}/refresh`, { method: 'POST' });
            toast.info({ message: dict.refreshStarted });
            await queryClient.invalidateQueries({ queryKey: ['waveyard'] });
        } catch (error) {
            toast.error({ message: (error as Error).message });
        }
    };

    const openPlaylist = async () => {
        const server = useAuthStore.getState().currentServer;
        if (!server?.ndCredential) return;
        const response = await fetch(`${server.url.replace(/\/+$/, '')}/api/playlist?_end=1000`, {
            headers: { 'x-nd-authorization': `Bearer ${server.ndCredential}` },
        });
        const playlists: { id: string; path?: string }[] = response.ok ? await response.json() : [];
        const match = playlists.find((p) => p.path?.endsWith(`waveyard-${job.id}.m3u`));
        if (match) {
            navigate(AppRoute.PLAYLISTS_DETAIL_SONGS.replace(':playlistId', match.id));
        }
    };

    const remove = () => {
        openModal({
            children: (
                <ConfirmModal
                    labels={{ confirm: dict.delete }}
                    onConfirm={async () => {
                        try {
                            await waveyardFetch(`/imports/${job.id}`, { method: 'DELETE' });
                            toast.success({ message: dict.deleted });
                            await queryClient.invalidateQueries();
                        } catch (error) {
                            toast.error({ message: (error as Error).message });
                        }
                        closeAllModals();
                    }}
                >
                    <Text>{dict.deleteConfirm}</Text>
                </ConfirmModal>
            ),
            title: job.name,
        });
    };

    return (
        <Stack className={styles.importRow} gap="xs">
            <Group gap="sm" justify="space-between" wrap="nowrap">
                <Group gap="sm" style={{ minWidth: 0 }} wrap="nowrap">
                    <Badge className={styles.sourceBadge} variant="light">
                        {job.source === 'spotify' ? 'Spotify' : 'YouTube'}
                    </Badge>
                    <Text
                        className={styles.importName}
                        fw={600}
                        isLink={!running}
                        onClick={running ? undefined : openPlaylist}
                        title={job.url}
                    >
                        {job.name}
                    </Text>
                </Group>
                <Group gap={4} wrap="nowrap">
                    <ActionIcon
                        disabled={running}
                        icon="refresh"
                        onClick={refresh}
                        tooltip={{ label: dict.refresh }}
                        variant="subtle"
                    />
                    <ActionIcon
                        disabled={running}
                        icon="delete"
                        onClick={remove}
                        tooltip={{ label: dict.delete }}
                        variant="subtle"
                    />
                </Group>
            </Group>
            <Group gap="sm" justify="space-between">
                <Text c={statusColor} size="xs">
                    {dict.status[job.status]}
                    {job.error ? ` - ${job.error}` : ''}
                </Text>
                <Text isMuted size="xs">
                    {job.total > 0 && format(dict.tracks, { done: job.done, total: job.total })}
                    {job.failed > 0 && ` · ${format(dict.tracksFailed, { failed: job.failed })}`}
                    {!running &&
                        job.syncedAt &&
                        ` · ${dict.lastSynced} ${new Date(job.syncedAt * 1000).toLocaleString()}`}
                </Text>
            </Group>
            {running && (
                <Progress
                    animated={job.status !== 'downloading'}
                    radius="xl"
                    size="sm"
                    striped
                    value={job.status === 'downloading' ? percent : 100}
                />
            )}
        </Stack>
    );
};

const ImportRouteWithBoundary = () => (
    <PageErrorBoundary>
        <ImportRoute />
    </PageErrorBoundary>
);

export default ImportRouteWithBoundary;
