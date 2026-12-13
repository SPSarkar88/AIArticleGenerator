import { useMemo, useState } from "react";
import {
  ActionIcon,
  Badge,
  Button,
  Card,
  Container,
  Group,
  Loader,
  Modal,
  MultiSelect,
  NumberInput,
  Select,
  SimpleGrid,
  Stack,
  Switch,
  Text,
  Textarea,
  TextInput,
  ThemeIcon,
  Title,
  Tooltip,
} from "@mantine/core";
import { notifications } from "@mantine/notifications";
import {
  IconBook2,
  IconChecklist,
  IconFiles,
  IconMessage2,
  IconPlus,
  IconRefresh,
  IconSearch,
  IconTrash,
} from "@tabler/icons-react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import type { Project, ProjectInput } from "../api/types";
import { notifyError, StatusBadge } from "../components/Feedback";
import { useApi } from "../lib/useApi";
import { formatDate, formatTokens, truncate } from "../lib/format";

const CONTENT_TYPES = [
  "technical article",
  "tutorial",
  "deep dive",
  "case study",
  "list article",
  "documentation",
  "opinion piece",
];

const SKILL_LEVELS = ["beginner", "intermediate", "advanced", "expert"];

const EMPTY_FORM: ProjectInput = {
  topic: "",
  content_type: "technical article",
  technology_stack: "",
  target_audience: "",
  skill_level: "intermediate",
  context: "",
  learning_objectives: "",
  prerequisites: "",
  desired_length: "1500-2000 words",
  technical_depth: "practical, with trade-offs",
  writing_style: "clear, direct, and example-driven",
  final_deliverable: "Publication-ready Markdown article",
  seo_requested: false,
  settings: { allow_draft_export: false },
};

export function DashboardPage() {
  const [query, setQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState<string | null>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [form, setForm] = useState<ProjectInput>(EMPTY_FORM);
  const [saving, setSaving] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<Project | null>(null);
  const navigate = useNavigate();

  const { data, loading, error, reload } = useApi(
    () => api.projects.list({ q: query || undefined, status: statusFilter || undefined }),
    [query, statusFilter],
  );

  const projects = data?.items ?? [];
  const stats = useMemo(() => {
    const finalized = projects.filter((project) => project.status === "finalized").length;
    const inProgress = projects.length - finalized;
    const knownTokens = projects.reduce((total, project) => total + (project.total_tokens ?? 0), 0);
    const executions = projects.reduce((total, project) => total + (project.execution_count ?? 0), 0);
    return { finalized, inProgress, knownTokens, executions };
  }, [projects]);

  function update<K extends keyof ProjectInput>(key: K, value: ProjectInput[K]) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  async function handleCreate() {
    if (!form.topic.trim()) {
      notifications.show({ title: "Topic required", message: "Add a topic before creating the project.", color: "orange" });
      return;
    }
    setSaving(true);
    try {
      const project = await api.projects.create(form);
      notifications.show({ title: "Project created", message: project.topic, color: "green" });
      setModalOpen(false);
      setForm(EMPTY_FORM);
      navigate(`/projects/${project.id}`);
    } catch (caught) {
      notifyError(caught);
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete() {
    if (!deleteTarget) return;
    try {
      await api.projects.remove(deleteTarget.id);
      notifications.show({ title: "Project deleted", message: deleteTarget.topic, color: "green" });
      setDeleteTarget(null);
      await reload();
    } catch (caught) {
      notifyError(caught);
    }
  }

  return (
    <Container fluid py="md">
      <Group justify="space-between" align="flex-end" mb="lg">
        <div>
          <Title order={2}>Editorial projects</Title>
          <Text c="dimmed" size="sm">
            Structured prompt → outline → article → review → export, with immutable versions and auditable safety.
          </Text>
        </div>
        <Group>
          <Tooltip label="Refresh">
            <ActionIcon variant="light" size="lg" onClick={() => void reload()} loading={loading}>
              <IconRefresh size={18} />
            </ActionIcon>
          </Tooltip>
          <Button leftSection={<IconPlus size={16} />} onClick={() => setModalOpen(true)}>
            New project
          </Button>
        </Group>
      </Group>

      <SimpleGrid cols={{ base: 2, sm: 4 }} mb="lg">
        <Card withBorder padding="md">
          <Text size="xs" c="dimmed" tt="uppercase" fw={700}>Projects</Text>
          <Text fw={700} fz={28}>{data?.total ?? "—"}</Text>
        </Card>
        <Card withBorder padding="md">
          <Text size="xs" c="dimmed" tt="uppercase" fw={700}>In progress</Text>
          <Text fw={700} fz={28}>{stats.inProgress}</Text>
        </Card>
        <Card withBorder padding="md">
          <Text size="xs" c="dimmed" tt="uppercase" fw={700}>Finalized</Text>
          <Text fw={700} fz={28}>{stats.finalized}</Text>
        </Card>
        <Card withBorder padding="md">
          <Text size="xs" c="dimmed" tt="uppercase" fw={700}>Known tokens</Text>
          <Text fw={700} fz={28}>{formatTokens(stats.knownTokens)}</Text>
          <Text size="xs" c="dimmed">{stats.executions} executions</Text>
        </Card>
      </SimpleGrid>

      <Group mb="md">
        <TextInput
          flex={1}
          placeholder="Search topic or context"
          leftSection={<IconSearch size={16} />}
          value={query}
          onChange={(event) => setQuery(event.currentTarget.value)}
        />
        <Select
          w={220}
          placeholder="All statuses"
          clearable
          value={statusFilter}
          onChange={setStatusFilter}
          data={[
            "draft",
            "prompt_generated",
            "prompt_approved",
            "article_generated",
            "editing",
            "review_completed",
            "safety_check_failed",
            "finalized",
          ].map((status) => ({ value: status, label: status.replace(/_/g, " ") }))}
        />
      </Group>

      {loading && !data ? (
        <Group justify="center" py="xl"><Loader /></Group>
      ) : error ? (
        <Card withBorder padding="lg">
          <Text c="red" mb="sm">Could not load projects.</Text>
          <Button variant="light" onClick={() => void reload()}>Retry</Button>
        </Card>
      ) : projects.length === 0 ? (
        <Card withBorder padding="xl">
          <Stack align="center" gap="xs">
            <ThemeIcon size={52} radius="xl" variant="light"><IconBook2 size={28} /></ThemeIcon>
            <Title order={4}>No projects yet</Title>
            <Text c="dimmed" ta="center" maw={520}>
              Create a project with the topic, audience, constraints, and deliverable. The server checks
              the project input for prohibited content before anything is saved.
            </Text>
            <Button mt="sm" leftSection={<IconPlus size={16} />} onClick={() => setModalOpen(true)}>
              Create the first project
            </Button>
          </Stack>
        </Card>
      ) : (
        <Stack gap="sm">
          {projects.map((project) => (
            <Card
              key={project.id}
              withBorder
              padding="md"
              style={{ cursor: "pointer" }}
              onClick={() => navigate(`/projects/${project.id}`)}
            >
              <Group justify="space-between" align="flex-start" wrap="nowrap">
                <Stack gap={4} style={{ flex: 1 }}>
                  <Group gap="sm">
                    <StatusBadge status={project.status} />
                    <Badge variant="outline" color="gray">{project.content_type}</Badge>
                    {project.seo_requested && <Badge variant="light" color="grape">SEO</Badge>}
                  </Group>
                  <Title order={4}>{truncate(project.topic, 110)}</Title>
                  <Text size="sm" c="dimmed">
                    {project.technology_stack || "No stack specified"}
                    {project.target_audience ? ` • ${project.target_audience}` : ""}
                  </Text>
                  <Group gap="lg" mt={4}>
                    <Group gap={4}><IconFiles size={15} /><Text size="xs">{project.article_count ?? 0} articles</Text></Group>
                    <Group gap={4}><IconChecklist size={15} /><Text size="xs">{project.article_version_count ?? 0} versions</Text></Group>
                    <Group gap={4}><IconMessage2 size={15} /><Text size="xs">{project.review_count ?? 0} reviews</Text></Group>
                    <Text size="xs" c="dimmed">Updated {formatDate(project.last_activity_at)}</Text>
                  </Group>
                </Stack>
                <Tooltip label="Delete project">
                  <ActionIcon
                    color="red"
                    variant="subtle"
                    onClick={(event) => {
                      event.stopPropagation();
                      setDeleteTarget(project);
                    }}
                  >
                    <IconTrash size={16} />
                  </ActionIcon>
                </Tooltip>
              </Group>
            </Card>
          ))}
        </Stack>
      )}

      <Modal
        opened={modalOpen}
        onClose={() => setModalOpen(false)}
        title="Create a new project"
        size="xl"
        scrollAreaComponent={undefined}
      >
        <Stack>
          <Textarea
            label="Topic"
            description="What the article is about. This is checked by the safety policy."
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
              data={SKILL_LEVELS}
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
            minRows={2}
            value={form.context}
            onChange={(event) => update("context", event.currentTarget.value)}
          />
          <SimpleGrid cols={{ base: 1, sm: 2 }}>
            <Textarea
              label="Learning objectives"
              minRows={2}
              value={form.learning_objectives}
              onChange={(event) => update("learning_objectives", event.currentTarget.value)}
            />
            <Textarea
              label="Prerequisites"
              minRows={2}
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
          <Group justify="space-between">
            <Switch
              label="Request SEO metadata"
              checked={form.seo_requested}
              onChange={(event) => update("seo_requested", event.currentTarget.checked)}
            />
            <Switch
              label="Allow draft export (off by default)"
              checked={Boolean(form.settings?.allow_draft_export)}
              onChange={(event) =>
                update("settings", {
                  ...(form.settings ?? {}),
                  allow_draft_export: event.currentTarget.checked,
                })
              }
            />
          </Group>
          <Group justify="flex-end" mt="sm">
            <Button variant="default" onClick={() => setModalOpen(false)}>Cancel</Button>
            <Button loading={saving} onClick={() => void handleCreate()}>Create project</Button>
          </Group>
        </Stack>
      </Modal>

      <Modal opened={Boolean(deleteTarget)} onClose={() => setDeleteTarget(null)} title="Delete project">
        <Text size="sm">
          Delete <b>{deleteTarget?.topic}</b>? Prompts, articles, reviews, safety events, and executions
          for this project will be removed.
        </Text>
        <Group justify="flex-end" mt="lg">
          <Button variant="default" onClick={() => setDeleteTarget(null)}>Cancel</Button>
          <Button color="red" onClick={() => void handleDelete()}>Delete</Button>
        </Group>
      </Modal>
    </Container>
  );
}
