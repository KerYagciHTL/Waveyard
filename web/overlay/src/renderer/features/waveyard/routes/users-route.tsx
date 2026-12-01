import { useQueryClient } from '@tanstack/react-query';
import { FormEvent, useState } from 'react';
import { Navigate } from 'react-router';

import styles from '../components/waveyard.module.css';

import { PageHeader } from '/@/renderer/components/page-header/page-header';
import { AnimatedPage } from '/@/renderer/features/shared/components/animated-page';
import { LibraryHeaderBar } from '/@/renderer/features/shared/components/library-header-bar';
import { PageErrorBoundary } from '/@/renderer/features/shared/components/page-error-boundary';
import {
    formatBytes,
    GB,
    useWaveyardMe,
    useWaveyardUsers,
    waveyardFetch,
    WaveyardUser,
    WaveyardUsers,
} from '/@/renderer/features/waveyard/api';
import { useWaveyardText } from '/@/renderer/features/waveyard/i18n';
import { AppRoute } from '/@/renderer/router/routes';
import { ActionIcon } from '/@/shared/components/action-icon/action-icon';
import { Badge } from '/@/shared/components/badge/badge';
import { Button } from '/@/shared/components/button/button';
import { Group } from '/@/shared/components/group/group';
import { Icon } from '/@/shared/components/icon/icon';
import { closeAllModals, ConfirmModal, openModal } from '/@/shared/components/modal/modal';
import { NumberInput } from '/@/shared/components/number-input/number-input';
import { PasswordInput } from '/@/shared/components/password-input/password-input';
import { Progress } from '/@/shared/components/progress/progress';
import { ScrollArea } from '/@/shared/components/scroll-area/scroll-area';
import { Stack } from '/@/shared/components/stack/stack';
import { TextInput } from '/@/shared/components/text-input/text-input';
import { Text } from '/@/shared/components/text/text';
import { toast } from '/@/shared/components/toast/toast';

const toGb = (bytes: number) => Math.round((bytes / GB) * 10) / 10;
const fromGb = (gb: number | string) => Math.round(Number(gb) * GB);

const useErrorMessage = () => {
    const { dict } = useWaveyardText();
    return (error: unknown) => {
        const message = (error as Error).message;
        return dict.errors[message] ?? message;
    };
};

/** Writes the fresh user list from a mutation response into the cache. */
const useApplyUsers = () => {
    const queryClient = useQueryClient();
    return async (data: WaveyardUsers) => {
        queryClient.setQueriesData({ queryKey: ['waveyard'] }, (old: unknown) =>
            old && typeof old === 'object' && 'users' in old ? data : old,
        );
        await queryClient.invalidateQueries({ queryKey: ['waveyard'] });
    };
};

const UsersRoute = () => {
    const { dict, format } = useWaveyardText();
    const { data: me } = useWaveyardMe();
    const { data } = useWaveyardUsers();

    if (me && me.role !== 'admin') {
        return <Navigate replace to={AppRoute.WAVEYARD_IMPORT} />;
    }

    const free = data ? Math.max(data.totalBytes - data.allocatedBytes, 0) : 0;

    return (
        <AnimatedPage>
            <PageHeader>
                <LibraryHeaderBar ignoreMaxWidth>
                    <LibraryHeaderBar.Title>{dict.usersTitle}</LibraryHeaderBar.Title>
                </LibraryHeaderBar>
            </PageHeader>
            <ScrollArea style={{ height: '100%' }}>
                <Stack className={styles.page} gap="lg">
                    {data && (
                        <Stack className={styles.card} gap={6}>
                            <Group gap="sm" justify="space-between">
                                <Text fw={600} size="sm">
                                    {format(dict.allocated, {
                                        allocated: formatBytes(data.allocatedBytes),
                                        total: formatBytes(data.totalBytes),
                                    })}
                                </Text>
                                <Text isMuted size="sm">
                                    {format(dict.unassigned, { free: formatBytes(free) })}
                                </Text>
                            </Group>
                            <Progress
                                radius="xl"
                                size="md"
                                value={(data.allocatedBytes / data.totalBytes) * 100}
                            />
                            <Text isMuted size="xs">
                                {format(dict.storageUsed, {
                                    limit: formatBytes(data.totalBytes),
                                    used: formatBytes(data.usedBytes),
                                })}
                            </Text>
                        </Stack>
                    )}
                    <AddUserForm freeBytes={free} />
                    <Stack gap="sm">
                        {data?.users.map((user) => (
                            <UserRow key={user.id} user={user} />
                        ))}
                    </Stack>
                </Stack>
            </ScrollArea>
        </AnimatedPage>
    );
};

const AddUserForm = ({ freeBytes }: { freeBytes: number }) => {
    const { dict } = useWaveyardText();
    const errorMessage = useErrorMessage();
    const applyUsers = useApplyUsers();
    const [username, setUsername] = useState('');
    const [password, setPassword] = useState('');
    const [limitGb, setLimitGb] = useState<number | string>(1);
    const [loading, setLoading] = useState(false);

    const canSubmit = username.trim().length >= 2 && password.length >= 8 && Number(limitGb) > 0;

    const handleSubmit = async (e: FormEvent) => {
        e.preventDefault();
        if (!canSubmit) return;
        setLoading(true);
        try {
            const data = await waveyardFetch<WaveyardUsers>('/admin/users', {
                body: JSON.stringify({
                    limitBytes: fromGb(limitGb),
                    password,
                    username: username.trim(),
                }),
                method: 'POST',
            });
            await applyUsers(data);
            setUsername('');
            setPassword('');
            toast.success({ message: dict.userCreated });
        } catch (error) {
            toast.error({ message: errorMessage(error) });
        } finally {
            setLoading(false);
        }
    };

    return (
        <form onSubmit={handleSubmit}>
            <Stack className={styles.card} gap="sm">
                <Text fw={600}>{dict.addUser}</Text>
                <Group align="flex-start" gap="sm" grow>
                    <TextInput
                        autoComplete="off"
                        label={dict.username}
                        onChange={(e) => setUsername(e.currentTarget.value)}
                        value={username}
                    />
                    <PasswordInput
                        autoComplete="new-password"
                        label={dict.initialPassword}
                        onChange={(e) => setPassword(e.currentTarget.value)}
                        value={password}
                    />
                    <NumberInput
                        decimalScale={1}
                        label={dict.limitGb}
                        max={toGb(freeBytes)}
                        min={0.1}
                        onChange={setLimitGb}
                        step={0.5}
                        value={limitGb}
                    />
                </Group>
                <Group gap="sm" justify="space-between">
                    <Text isMuted size="xs">
                        {dict.initialPasswordHint}
                    </Text>
                    <Button
                        disabled={!canSubmit}
                        leftSection={<Icon icon="plus" />}
                        loading={loading}
                        type="submit"
                        variant="filled"
                    >
                        {dict.addUser}
                    </Button>
                </Group>
            </Stack>
        </form>
    );
};

const UserRow = ({ user }: { user: WaveyardUser }) => {
    const { dict, format } = useWaveyardText();
    const errorMessage = useErrorMessage();
    const applyUsers = useApplyUsers();
    const [limitGb, setLimitGb] = useState<number | string>(toGb(user.limitBytes));
    const [saving, setSaving] = useState(false);
    const changed = fromGb(limitGb) !== fromGb(toGb(user.limitBytes));
    const percent = user.limitBytes ? Math.min((user.usedBytes / user.limitBytes) * 100, 100) : 0;

    const saveLimit = async () => {
        setSaving(true);
        try {
            const data = await waveyardFetch<WaveyardUsers>(`/admin/users/${user.id}`, {
                body: JSON.stringify({ limitBytes: fromGb(limitGb) }),
                method: 'PATCH',
            });
            await applyUsers(data);
            toast.success({ message: dict.saved });
        } catch (error) {
            toast.error({ message: errorMessage(error) });
        } finally {
            setSaving(false);
        }
    };

    const resetPassword = () => {
        openModal({
            children: <ResetPasswordForm user={user} />,
            title: `${dict.resetPassword}: ${user.username}`,
        });
    };

    const remove = () => {
        openModal({
            children: (
                <ConfirmModal
                    labels={{ cancel: dict.cancel, confirm: dict.deleteUser }}
                    onConfirm={async () => {
                        try {
                            const data = await waveyardFetch<WaveyardUsers>(
                                `/admin/users/${user.id}`,
                                { method: 'DELETE' },
                            );
                            await applyUsers(data);
                            toast.success({ message: dict.userDeleted });
                        } catch (error) {
                            toast.error({ message: errorMessage(error) });
                        }
                        closeAllModals();
                    }}
                >
                    <Text>
                        {format(dict.deleteUserConfirm, {
                            name: user.username,
                            used: formatBytes(user.usedBytes),
                        })}
                    </Text>
                </ConfirmModal>
            ),
            title: dict.deleteUser,
        });
    };

    return (
        <Stack className={styles.importRow} gap="xs">
            <Group gap="sm" justify="space-between" wrap="nowrap">
                <Group gap="sm" style={{ minWidth: 0 }} wrap="nowrap">
                    <Text className={styles.importName} fw={600}>
                        {user.username}
                    </Text>
                    {user.role === 'admin' && (
                        <Badge className={styles.sourceBadge} variant="light">
                            {dict.adminRole}
                        </Badge>
                    )}
                    {user.mustChangePassword && (
                        <Text isMuted size="xs">
                            {dict.mustChangePassword}
                        </Text>
                    )}
                </Group>
                {user.role !== 'admin' && (
                    <Group gap={4} wrap="nowrap">
                        <ActionIcon
                            icon="lock"
                            onClick={resetPassword}
                            tooltip={{ label: dict.resetPassword }}
                            variant="subtle"
                        />
                        <ActionIcon
                            icon="delete"
                            onClick={remove}
                            tooltip={{ label: dict.deleteUser }}
                            variant="subtle"
                        />
                    </Group>
                )}
            </Group>
            <Progress
                color={percent >= 100 ? 'red' : undefined}
                radius="xl"
                size="sm"
                value={percent}
            />
            <Group align="flex-end" gap="sm" justify="space-between">
                <Text isMuted size="xs">
                    {format(dict.userStorage, {
                        limit: formatBytes(user.limitBytes),
                        used: formatBytes(user.usedBytes),
                    })}
                    {' · '}
                    {format(dict.userImports, { count: user.imports })}
                </Text>
                <Group align="flex-end" gap="xs" wrap="nowrap">
                    <NumberInput
                        aria-label={dict.limitGb}
                        decimalScale={1}
                        min={0.1}
                        onChange={setLimitGb}
                        rightSection={<Text size="xs">GB</Text>}
                        step={0.5}
                        value={limitGb}
                        width={110}
                    />
                    <Button
                        disabled={!changed}
                        loading={saving}
                        onClick={saveLimit}
                        size="sm"
                        variant="default"
                    >
                        {dict.save}
                    </Button>
                </Group>
            </Group>
        </Stack>
    );
};

const ResetPasswordForm = ({ user }: { user: WaveyardUser }) => {
    const { dict } = useWaveyardText();
    const errorMessage = useErrorMessage();
    const applyUsers = useApplyUsers();
    const [password, setPassword] = useState('');
    const [loading, setLoading] = useState(false);

    const handleSubmit = async (e: FormEvent) => {
        e.preventDefault();
        if (password.length < 8) return;
        setLoading(true);
        try {
            const data = await waveyardFetch<WaveyardUsers>(`/admin/users/${user.id}`, {
                body: JSON.stringify({ password }),
                method: 'PATCH',
            });
            await applyUsers(data);
            toast.success({ message: dict.saved });
            closeAllModals();
        } catch (error) {
            toast.error({ message: errorMessage(error) });
        } finally {
            setLoading(false);
        }
    };

    return (
        <form onSubmit={handleSubmit}>
            <Stack gap="md">
                <Text isMuted size="sm">
                    {dict.resetPasswordHint}
                </Text>
                <PasswordInput
                    autoComplete="new-password"
                    data-autofocus
                    label={dict.newPassword}
                    onChange={(e) => setPassword(e.currentTarget.value)}
                    value={password}
                />
                <Button
                    disabled={password.length < 8}
                    loading={loading}
                    type="submit"
                    variant="filled"
                >
                    {dict.save}
                </Button>
            </Stack>
        </form>
    );
};

const UsersRouteWithBoundary = () => (
    <PageErrorBoundary>
        <UsersRoute />
    </PageErrorBoundary>
);

export default UsersRouteWithBoundary;
