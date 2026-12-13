import { useState } from "react";
import {
  Alert,
  Badge,
  Button,
  Card,
  Group,
  Loader,
  SimpleGrid,
  Stack,
  Switch,
  Text,
  Title,
} from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { IconDownload, IconInfoCircle, IconLock, IconLockOpen } from "@tabler/icons-react";
import { api } from "../../api/client";
import type { Article, Project } from "../../api/types";
import { notifyError, StatusBadge } from "../../components/Feedback";
import { useApi } from "../../lib/useApi";
import { formatDate } from "../../lib/format";

export function ExportTab({
  project,
  article,
  onChanged,
}: {
  project: Project;
  article: Article | null;
  onChanged: () => void;
}) {
  const statusQuery = useApi(
    () => api.safety.status(project.id, article?.id),
    [project.id, article?.id],
  );
  const [busy, setBusy] = useState<string | null>(null);
  const status = statusQuery.data;

  async function toggleDraftExport(checked: boolean) {
    setBusy("settings");
    try {
      await api.updateProjectSettings(project.id, { allow_draft_export: checked });
      notifications.show({
        title: "Export setting saved",
        message: checked ? "Draft export enabled. Finalize when ready." : "Draft export disabled.",
        color: "green",
      });
      await statusQuery.reload();
      onChanged();
    } catch (caught) {
      notifyError(caught);
    } finally {
      setBusy(null);
    }
  }

  async function download() {
    if (!article) return;
    setBusy("export");
    try {
      const result = await api.exportMarkdown(article.id);
      const url = URL.createObjectURL(result.blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = result.filename;
      anchor.click();
      URL.revokeObjectURL(url);
      notifications.show({
        title: result.draft ? "Draft Markdown exported" : "Markdown exported",
        message: result.filename,
        color: "green",
      });
    } catch (caught) {
      notifyError(caught);
    } finally {
      setBusy(null);
    }
  }

  if (statusQuery.loading && !statusQuery.data) {
    return <Group justify="center" py="xl"><Loader /></Group>;
  }

  return (
    <Stack>
      <Card withBorder padding="lg">
        <Group justify="space-between" mb="md">
          <Group>
            <IconDownload size={24} color="var(--mantine-color-indigo-6)" />
            <div>
              <Title order={4}>Export Markdown</Title>
              <Text size="sm" c="dimmed">The export endpoint re-runs the safety policy against the exact stored content.</Text>
            </div>
          </Group>
          <Button
            leftSection={<IconDownload size={16} />}
            loading={busy === "export"}
            disabled={!article}
            onClick={() => void download()}
          >
            Download .md
          </Button>
        </Group>

        <SimpleGrid cols={{ base: 1, sm: 4 }} mb="md">
          <Info label="Article" value={article?.title ?? "No article"} />
          <Info label="Current version" value={article?.current_version_id ? `#${article.current_version_id}` : "—"} />
          <Info label="Words" value={article ? String(article.word_count) : "—"} />
          <Info label="Updated" value={article ? formatDate(article.updated_at) : "—"} />
        </SimpleGrid>

        <Group justify="space-between" mb="sm">
          <Group>
            <Text fw={600} size="sm">Export readiness</Text>
            {status?.export_ready ? <Badge color="green">Ready</Badge> : <Badge color="orange">Blocked</Badge>}
            {status?.latest_decision && <StatusBadge status={status.latest_decision} />}
          </Group>
          <Switch
            label="Allow draft export"
            checked={project.settings?.allow_draft_export ?? false}
            disabled={busy === "settings"}
            onChange={(event) => void toggleDraftExport(event.currentTarget.checked)}
          />
        </Group>

        {status?.export_ready ? (
          <Alert color="green" variant="light" icon={<IconLockOpen size={18} />}>
            Required checks pass. Finalized exports have {"X-Export-Draft: false"}.
          </Alert>
        ) : (
          <Alert color="orange" variant="light" icon={<IconLock size={18} />} title="Export is gated">
            <Stack gap={4}>
              {(status?.reasons ?? ["Safety status unavailable."]).map((reason, index) => (
                <Text key={index} size="sm">• {reason}</Text>
              ))}
            </Stack>
          </Alert>
        )}
      </Card>

      <Alert color="blue" variant="light" icon={<IconInfoCircle size={18} />}>
        <Text size="sm">
          A finalized project requires an approved prompt, article content, and an ALLOW decision at
          the export stage. Review is optional. Enabling draft export relaxes the finalization gate,
          but never the safety check.
        </Text>
      </Alert>
    </Stack>
  );
}

function Info({ label, value }: { label: string; value: string }) {
  return (
    <Card withBorder padding="sm">
      <Text size="xs" c="dimmed" tt="uppercase" fw={700}>{label}</Text>
      <Text size="sm" fw={600} lineClamp={2}>{value}</Text>
    </Card>
  );
}
