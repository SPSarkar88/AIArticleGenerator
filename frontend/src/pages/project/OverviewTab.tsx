import { useEffect, useState } from "react";
import {
  Alert,
  Badge,
  Button,
  Card,
  Grid,
  Group,
  Select,
  SimpleGrid,
  Stack,
  Switch,
  Text,
  Textarea,
  TextInput,
  Title,
} from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { IconDeviceFloppy, IconInfoCircle } from "@tabler/icons-react";
import { api } from "../../api/client";
import type { Project } from "../../api/types";
import { notifyError } from "../../components/Feedback";
import { formatDate, formatTokens } from "../../lib/format";

const CONTENT_TYPES = [
  "technical article",
  "tutorial",
  "deep dive",
  "case study",
  "list article",
  "documentation",
  "opinion piece",
];

export function OverviewTab({ project, onChanged }: { project: Project; onChanged: () => void }) {
  const [form, setForm] = useState(project);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    setForm(project);
  }, [project]);

  function update<K extends keyof Project>(key: K, value: Project[K]) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  async function save() {
    setSaving(true);
    try {
      await api.projects.update(project.id, {
        topic: form.topic,
        content_type: form.content_type,
        technology_stack: form.technology_stack,
        target_audience: form.target_audience,
        skill_level: form.skill_level,
        context: form.context,
        learning_objectives: form.learning_objectives,
        prerequisites: form.prerequisites,
        desired_length: form.desired_length,
        technical_depth: form.technical_depth,
        writing_style: form.writing_style,
        final_deliverable: form.final_deliverable,
        seo_requested: form.seo_requested,
        settings: {
          allow_draft_export: form.settings?.allow_draft_export ?? false,
          writing_preferences: form.settings?.writing_preferences ?? {},
          metadata_preferences: form.settings?.metadata_preferences ?? {},
        },
      });
      notifications.show({ title: "Project saved", message: "Project input was re-checked by the safety policy.", color: "green" });
      onChanged();
    } catch (caught) {
      notifyError(caught);
    } finally {
      setSaving(false);
    }
  }

  return (
    <Grid gutter="lg">
      <Grid.Col span={{ base: 12, lg: 8 }}>
        <Card withBorder padding="lg">
          <Group justify="space-between" mb="md">
            <Title order={4}>Project brief</Title>
            <Button leftSection={<IconDeviceFloppy size={16} />} loading={saving} onClick={() => void save()}>
              Save changes
            </Button>
          </Group>
          <Stack>
            <Textarea
              label="Topic"
              required
              minRows={2}
              value={form.topic}
              onChange={(event) => update("topic", event.currentTarget.value)}
            />
            <SimpleGrid cols={{ base: 1, sm: 2 }}>
              <Select
                label="Content type"
                data={CONTENT_TYPES}
                value={form.content_type}
                onChange={(value) => update("content_type", value ?? "technical article")}
                allowDeselect={false}
              />
              <Select
                label="Skill level"
                data={["beginner", "intermediate", "advanced", "expert"]}
                value={form.skill_level}
                onChange={(value) => update("skill_level", value ?? "intermediate")}
                allowDeselect={false}
              />
              <TextInput
                label="Technology stack"
                value={form.technology_stack}
                onChange={(event) => update("technology_stack", event.currentTarget.value)}
              />
              <TextInput
                label="Target audience"
                value={form.target_audience}
                onChange={(event) => update("target_audience", event.currentTarget.value)}
              />
              <TextInput
                label="Desired length"
                value={form.desired_length}
                onChange={(event) => update("desired_length", event.currentTarget.value)}
              />
              <TextInput
                label="Technical depth"
                value={form.technical_depth}
                onChange={(event) => update("technical_depth", event.currentTarget.value)}
              />
            </SimpleGrid>
            <Textarea
              label="Context"
              minRows={3}
              value={form.context}
              onChange={(event) => update("context", event.currentTarget.value)}
            />
            <SimpleGrid cols={{ base: 1, sm: 2 }}>
              <Textarea
                label="Learning objectives"
                minRows={3}
                value={form.learning_objectives}
                onChange={(event) => update("learning_objectives", event.currentTarget.value)}
              />
              <Textarea
                label="Prerequisites"
                minRows={3}
                value={form.prerequisites}
                onChange={(event) => update("prerequisites", event.currentTarget.value)}
              />
            </SimpleGrid>
            <SimpleGrid cols={{ base: 1, sm: 2 }}>
              <TextInput
                label="Writing style"
                value={form.writing_style}
                onChange={(event) => update("writing_style", event.currentTarget.value)}
              />
              <TextInput
                label="Final deliverable"
                value={form.final_deliverable}
                onChange={(event) => update("final_deliverable", event.currentTarget.value)}
              />
            </SimpleGrid>
            <Group>
              <Switch
                label="Request SEO metadata"
                checked={form.seo_requested}
                onChange={(event) => update("seo_requested", event.currentTarget.checked)}
              />
              <Switch
                label="Allow draft export"
                description="Safe default is off; finalization is still required."
                checked={form.settings?.allow_draft_export ?? false}
                onChange={(event) =>
                  update("settings", {
                    ...(form.settings ?? {
                      id: 0,
                      writing_preferences: {},
                      metadata_preferences: {},
                      local_compute_cost_per_1k_tokens: null,
                    }),
                    allow_draft_export: event.currentTarget.checked,
                  })
                }
              />
            </Group>
          </Stack>
        </Card>
      </Grid.Col>
      <Grid.Col span={{ base: 12, lg: 4 }}>
        <Stack>
          <Card withBorder padding="lg">
            <Title order={5} mb="sm">Pipeline</Title>
            <SimpleGrid cols={2}>
              <Stat label="Articles" value={form.article_count ?? 0} />
              <Stat label="Finalized" value={form.finalized_article_count ?? 0} />
              <Stat label="Prompt versions" value={form.latest_prompt_version ?? 0} />
              <Stat label="Article versions" value={form.article_version_count ?? 0} />
              <Stat label="Reviews" value={form.review_count ?? 0} />
              <Stat label="Executions" value={form.execution_count ?? 0} />
            </SimpleGrid>
            <Group mt="md">
              <Badge variant="light">Created {formatDate(form.created_at)}</Badge>
              <Badge variant="light" color="gray">Updated {formatDate(form.updated_at)}</Badge>
              <Badge variant="light" color="indigo">
                Known tokens {form.total_tokens === null || form.total_tokens === undefined ? "—" : formatTokens(form.total_tokens)}
              </Badge>
            </Group>
          </Card>
          <Alert color="blue" icon={<IconInfoCircle size={18} />} title="Safety is server-side">
            <Text size="sm">
              The deterministic policy checks project input, prompts, pre-generation context, model output,
              edits, regeneration, reviews, and export. The UI cannot disable these checks.
            </Text>
          </Alert>
        </Stack>
      </Grid.Col>
    </Grid>
  );
}

function Stat({ label, value }: { label: string; value: string | number }) {
  return (
    <Card withBorder padding="sm" bg="var(--mantine-color-gray-0)">
      <Text size="xs" c="dimmed" tt="uppercase" fw={700}>{label}</Text>
      <Text fw={700}>{value}</Text>
    </Card>
  );
}
