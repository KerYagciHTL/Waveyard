import { useQuery, useQueryClient } from '@tanstack/react-query';

import { useAuthStore } from '/@/renderer/store';

export type ImportStatus =
    | 'done'
    | 'downloading'
    | 'failed'
    | 'partial'
    | 'queued'
    | 'quota'
    | 'resolving';

export interface WaveyardImport {
    createdAt: number;
    done: number;
    error: null | string;
    failed: number;
    id: string;
    name: string;
    source: 'spotify' | 'youtube';
    status: ImportStatus;
    syncedAt: null | number;
    total: number;
    updatedAt: number;
    url: string;
}

export interface WaveyardStorage {
    freeBytes: number;
    full: boolean;
    limitBytes: number;
    usedBytes: number;
}

export const ACTIVE_STATUSES: ImportStatus[] = ['queued', 'resolving', 'downloading'];

export class WaveyardApiError extends Error {
    status: number;

    constructor(status: number, message: string) {
        super(message);
        this.status = status;
    }
}

const getServer = () => useAuthStore.getState().currentServer;

export const waveyardFetch = async <T>(path: string, init?: RequestInit): Promise<T> => {
    const server = getServer();
    if (!server?.ndCredential) {
        throw new WaveyardApiError(401, 'not authenticated');
    }

    const base = server.url.replace(/\/+$/, '');
    const response = await fetch(`${base}/waveyard/api${path}`, {
        ...init,
        headers: {
            'Content-Type': 'application/json',
            'x-nd-authorization': `Bearer ${server.ndCredential}`,
            ...(init?.headers || {}),
        },
    });

    if (!response.ok) {
        let message = response.statusText;
        try {
            const body = await response.json();
            message = body.detail || message;
        } catch {
            // ignore non-JSON errors
        }
        throw new WaveyardApiError(response.status, message);
    }

    return response.json() as Promise<T>;
};

const useServerKey = () => useAuthStore((state) => state.currentServer?.id ?? 'none');

export const useWaveyardMe = () => {
    const serverKey = useServerKey();
    return useQuery({
        queryFn: () => waveyardFetch<{ mustChangePassword: boolean; username: string }>('/me'),
        queryKey: ['waveyard', serverKey, 'me'],
        retry: 2,
        staleTime: 60_000,
    });
};

export const useWaveyardStorage = () => {
    const serverKey = useServerKey();
    return useQuery({
        queryFn: () => waveyardFetch<WaveyardStorage>('/storage'),
        queryKey: ['waveyard', serverKey, 'storage'],
        refetchInterval: 30_000,
        staleTime: 10_000,
    });
};

export const useWaveyardImports = () => {
    const serverKey = useServerKey();
    const queryClient = useQueryClient();
    return useQuery({
        queryFn: async () => {
            const data = await waveyardFetch<{
                imports: WaveyardImport[];
                storage: WaveyardStorage;
            }>('/imports');
            queryClient.setQueryData(['waveyard', serverKey, 'storage'], data.storage);
            return data;
        },
        queryKey: ['waveyard', serverKey, 'imports'],
        refetchInterval: (query) =>
            query.state.data?.imports.some((i) => ACTIVE_STATUSES.includes(i.status))
                ? 2_000
                : 30_000,
    });
};

export const useWaveyardPlaylistImport = (playlistId?: string) => {
    const serverKey = useServerKey();
    return useQuery({
        enabled: Boolean(playlistId),
        queryFn: () => waveyardFetch<{ import: null | WaveyardImport }>(`/playlists/${playlistId}`),
        queryKey: ['waveyard', serverKey, 'playlist', playlistId],
        refetchInterval: (query) =>
            query.state.data?.import && ACTIVE_STATUSES.includes(query.state.data.import.status)
                ? 2_000
                : false,
    });
};

export const formatBytes = (bytes: number) => {
    const gb = bytes / 1024 ** 3;
    if (gb >= 1) return `${gb.toFixed(gb >= 10 ? 0 : 1)} GB`;
    const mb = bytes / 1024 ** 2;
    return `${mb.toFixed(0)} MB`;
};
