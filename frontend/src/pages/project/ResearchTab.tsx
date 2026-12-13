import { useState } from "react";
import {
  Alert,
  Badge,
  Button,
  Card,
  Grid,
  Group,
  Loader,
  ScrollArea,
  Stack,
  Text,
  Textarea,
  TextInput,
  Title,
} from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { IconLink, IconPlus, IconSparkles, IconTrash } from "@tabler/icons-react";
import { api } from "../../api/client";
import type { Project } from "../../api/types";
import { MarkdownView } from "../../components/MarkdownView";
import { notifyError, StatusBadge } from "../../components/Feedback";
import { useApi } from "../../lib/useApi";
import { formatDate } from "../../lib/format";

const EMPTY_SOURCE = { url: "", title: "", excerpt: "" };

export function ResearchTab({ project, onChanged }: { project: Project; onChanged: () => void }) {
  const sourcesQuery = useApi(() => api.research.sources(project.id), [project.id]);
  const [source, setSource] = useState(EMPTY_SOURCE);
  const [instructions, setInstructions] = useState("");
  const [busy, setBusy] = useState<string | null>(null);

  const sources = sourcesQuery.data ?? [];

  async function addSource() {
    if (!source.url.trim() && !source.excerpt.trim()) {
      notifications.show({
        title: "Source required",
        message: "Provide a URL or an excerpt.",
        color: "orange",
      });
      return;
    }
    setBusy("add");
    try {
      await api.research.addSource(project.id, {
        url: source.url,
        title: source.title,
        excerpt: source.excerpt,
      });
      notifications.show({ title: "Research source added", message: "Checked by the safety policy.", color: "green" });
      setSource(EMPTY_SOURCE);
      await sourcesQuery.reload();
      onChanged();
    } catch (caught) {
      notifyError(caught);
    } finally {
      setBusy(null);
    }
  }

  async function removeSource(sourceId: number) {
    setBusy(`remove-${sourceId}`);
    try {
      await api.research.removeSource(project.id, sourceId);
      await sourcesQuery.reload();
      onChanged();
    } catch (caught) {
      notifyError(caught);
    } finally {
      setBusy(null);
    }
  }

  async function synthesize() {
    if (sources.length === 0) {
      notifications.show({ title: "No sources", message: "Add at least one research source first.", color: "orange" });
      return;
    }
    setBusy("synthesize");
    try {
      const result = await api.research.synthesize(project.id, instructions);
      notifications.show({
        title: "Research brief generated",
        message: `${result.source_count} source(s). Safety: ${result.safety.decision}.`,
        color: "green",
      });
      setInstructions("");
      onChanged();
    } catch (caught) {
      notifyError(caught);
    } finally {
      setBusy(null);
    }
  }

  if (sourcesQuery.loading && !sourcesQuery.data) {
    return <Group justify="center" py="xl"><Loader /></Group>;
  }

  return (
    <Grid gutter="lg">
      <Grid.Col span={{ base: 12, lg: 5 }}>
        <Stack>
          <Card withBorder padding="lg">
            <Group mb="sm">
              <IconLink size={20} color="var(--mantine-color-indigo-6)" />
              <Title order={4}>Research sources</Title>
              <Badge variant="light">{sources.length}</Badge>
            </Group>
            <Stack gap="xs">
              <TextInput
                label="URL"
                placeholder="https://..."
                value={source.url}
                onChange={(event) => setSource((current) => ({ ...current, url: event.currentTarget.value }))}
              />
              <TextInput
                label="Title"
                value={source.title}
                onChange={(event) => setSource((current) => ({ ...current, title: event.currentTarget.value }))}
              />
              <Textarea
                label="Excerpt or notes"
                description="Treated as untrusted data by the synthesis prompt."
                minRows={3}
                value={source.excerpt}
                onChange={(event) => setSource((current) => ({ ...current, excerpt: event.currentTarget.value }))}
              />
              <Group justify="flex-end">
                <Button leftSection={<IconPlus size={16} />} loading={busy === "add"} onClick={() => void addSource()}>
                  Add source
                </Button>
              </Group>
            </Stack>
          </Card>

          <Card withBorder padding="md">
            <Text fw={600} size="sm" mb="xs">Add source notes</Text>
            <ScrollArea.Autosize mah={300}>
              <Stack gap="xs">
                {sources.map((item) => (
                  <Card key={item.id} withBorder padding="sm">
                    <Group justify="space-between" wrap="nowrap" align="flex-start">
                      <Stack gap={2} style={{ flex: 1 }}>
                        <Group gap={6}>
                          <StatusBadge status={item.safety_decision} />
                          <Text size="sm" fw={600} lineClamp={1}>{item.title || item.url || "Untitled source"}</Text>
                        </Group>
                        {item.url && <Text size="xs" c="dimmed" lineClamp={1}>{item.url}</Text>}
                        {item.excerpt && <Text size="xs" lineClamp={3}>{item.excerpt}</Text>}
                        <Text size="xs" c="dimmed">{formatDate(item.created_at)}</Text>
                      </Stack>
                      <Button
                        size="compact-sm"
                        variant="subtle"
                        color="red"
                        loading={busy === `remove-${item.id}`}
                        onClick={() => void removeSource(item.id)}
                      >
                        <IconTrash size={14} />
                      </Button>
                    </Group>
                  </Card>
                ))}
                {sources.length === 0 && <Text size="sm" c="dimmed">No research sources yet.</Text>}
              </Stack>
            </ScrollArea.Autosize>
          </Card>
        </Stack>
      </Grid.Col>

      <Grid.Col span={{ base: 12, lg: 7 }}>
        <Card withBorder padding="lg" mb="md">
          <Group justify="space-between" mb="sm">
            <Title order={4}>Research brief</Title>
            <Button
              leftSection={<IconSparkles size={16} />}
              loading={busy === "synthesize"}
              onClick={() => void synthesize()}
            >
              Synthesize notes
            </Button>
          </Group>
          <Stack>
            <Textarea
              label="Synthesis instructions"
              minRows={2}
              value={instructions}
              onChange={(event) => setInstructions(event.currentTarget.value)}
              placeholder="Focus areas, claims to verify, or questions to answer."
            />
            <Alert color="blue" variant="light">
              Source excerpts and the model output are both moderated. The brief is stored on the project and
              is never treated as an approved article or a substitute for review.
            </Alert>
          </Stack>
        </Card>

        <Card withBorder padding="lg">
          <Group justify="space-between" mb="sm">
            <Title order={5}>Stored brief</Title>
            {project.research_summary && <Badge variant="light">Saved</Badge>}
          </Group>
          {project.research_summary ? (
            <Card withBorder bg="white" p="md" mah={560} style={{ overflowY: "auto" }}>
              <MarkdownView content={project.research_summary} />
            </Card>
          ) : (
            <Text size="sm" c="dimmed">No research brief generated yet.</Text>
          )}
        </Card>
      </Grid.Col>
    </Grid>
  );
}
