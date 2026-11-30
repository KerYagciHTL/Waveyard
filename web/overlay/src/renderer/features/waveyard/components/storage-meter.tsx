import styles from './waveyard.module.css';

import { formatBytes, useWaveyardStorage } from '/@/renderer/features/waveyard/api';
import { useWaveyardText } from '/@/renderer/features/waveyard/i18n';
import { Group } from '/@/shared/components/group/group';
import { Icon } from '/@/shared/components/icon/icon';
import { Progress } from '/@/shared/components/progress/progress';
import { Stack } from '/@/shared/components/stack/stack';
import { Text } from '/@/shared/components/text/text';

export const StorageMeter = ({ large }: { large?: boolean }) => {
    const { data } = useWaveyardStorage();
    const { dict, format } = useWaveyardText();

    if (!data) return null;

    const percent = Math.min(100, (data.usedBytes / data.limitBytes) * 100);
    const color = percent >= 95 ? 'red' : percent >= 80 ? 'orange' : undefined;

    return (
        <Stack className={large ? undefined : styles.meter} gap={6}>
            <Group gap="xs" justify="space-between" wrap="nowrap">
                <Group gap={6} wrap="nowrap">
                    <Icon color="muted" icon="folder" size={large ? 'lg' : 'sm'} />
                    <Text isMuted size={large ? 'sm' : 'xs'}>
                        {dict.storage}
                    </Text>
                </Group>
                <Text isMuted size={large ? 'sm' : 'xs'}>
                    {format(dict.storageUsed, {
                        limit: formatBytes(data.limitBytes),
                        used: formatBytes(data.usedBytes),
                    })}
                </Text>
            </Group>
            <Progress
                aria-label={dict.storage}
                color={color}
                radius="xl"
                size={large ? 'md' : 'sm'}
                value={percent}
            />
            {data.full && (
                <Text c="red" size="xs">
                    {dict.storageFull}
                </Text>
            )}
        </Stack>
    );
};
