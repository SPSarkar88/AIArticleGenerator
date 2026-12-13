import { useEffect, useMemo, useState } from "react";
import {
  Alert,
  Badge,
  Button,
  Card,
  Grid,
  Group,
  Loader,
  Menu,
  ScrollArea,
  Select,
  Stack,
  Tabs,
  Text,
  Textarea,
  TextInput,
  Title,
  Tooltip,
} from "@mantine/core";
import { notifications } from "@mantine/notifications";
import {
  IconCheck,
  IconDeviceFloppy,
  IconHistory,
  IconRefresh,
  IconSparkles,
  IconWand,
} from "@tabler/icons-react";
import { api } from "../../api/client";
import type { Article, PromptVersion } from "../../api/types";
import { MarkdownView } from "../../components/MarkdownView";
import { notifyError, StatusBadge } from "../../components/Feedback";
import { useApi } from "../../lib/useApi";
import { formatDate, truncate } from "../../lib/format";

export function PromptTab({
  article,
  onChanged,
}: {
  article: Article;
  onChanged: () => void;
}) {
  const versionsQuery = useApi(() => api.prompts.versions(article.id), [article.id]);
  const templatesQuery = useApi(() => api.prompts.templates(), []);
  const [selected, setSelected] = useState<PromptVersion | null>(null);
  const [content, setContent] = useState("");
  const [instructions, setInstructions] = useState("");
  const [templateId, setTemplateId] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const versions = versionsQuery.data ?? [];
  const templates = templatesQuery.data ?? [];
  const approved = useMemo(() => versions.find((version) => version.status === "approved"), [versions]);
  const dirty = selected ? content !== (selected.content ?? "") : content.trim().length > 0;

  useEffect(() => {
    if (selected || versions.length === 0) return;
    const preferred = versions.find((version) => version.status === "approved") ?? versions[0];
    let cancelled = false;
    if (typeof preferred.content === "string") {
      setSelected(preferred);
      setContent(preferred.content);
      return;
    }
    setBusy(`load-${preferred.id}`);
    void (async () => {
      try {
        const full = await api.prompts.version(article.id, preferred.id);
        if (cancelled) return;
        setSelected(full);
        setContent(full.content ?? "");
      } catch (caught) {
        if (!cancelled) notifyError(caught);
      } finally {
        if (!cancelled) setBusy(null);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [versions, selected, article.id]);

  useEffect(() => {
    if (!templateId && templates.length > 0) {
      const preferredTemplate = templates.find((template) => template.is_default) ?? templates[0];
      setTemplateId(String(preferredTemplate.id));
    }
  }, [templates, templateId]);

  async function loadVersion(version: PromptVersion) {
    if (typeof version.content === "string") {
      setSelected(version);
      setContent(version.content);
      return;
    }
    setBusy(`load-${version.id}`);
    try {
      const full = await api.prompts.version(article.id, version.id);
      setSelected(full);
      setContent(full.content ?? "");
    } catch (caught) {
      notifyError(caught);
    } finally {
      setBusy(null);
    }
  }

  async function refresh() {
    await versionsQuery.reload();
    onChanged();
  }

  async function generate() {
    const previousContent = content;
    const previousSelection = selected;
    setBusy("generate");
    setContent("");
    try {
      const result = await api.prompts.generateStream(
        article.id,
        templateId ? Number(templateId) : null,
        instructions,
        { onDelta: (text) => setContent((current) => current + text) },
      );
      notifications.show({ title: "Prompt generated", message: `Version ${result.prompt.version_no}`, color: "green" });
      setSelected(result.prompt);
      setContent(result.prompt.content);
      setInstructions("");
      await refresh();
    } catch (caught) {
      setContent(previousContent);
      setSelected(previousSelection);
      notifyError(caught);
    } finally {
      setBusy(null);
    }
  }

  async function refine() {
    if (!selected) return;
    if (!instructions.trim()) {
      notifications.show({ title: "Instructions required", message: "Describe how the prompt should change.", color: "orange" });
      return;
    }
    const previousContent = content;
    setBusy("refine");
    setContent("");
    try {
      const result = await api.prompts.refineStream(
        article.id,
        selected.id,
        instructions,
        { onDelta: (text) => setContent((current) => current + text) },
      );
      notifications.show({ title: "Prompt refined", message: `Version ${result.prompt.version_no}`, color: "green" });
      setSelected(result.prompt);
      setContent(result.prompt.content);
      setInstructions("");
      await refresh();
    } catch (caught) {
      setContent(previousContent);
      notifyError(caught);
    } finally {
      setBusy(null);
    }
  }

  async function save() {
    if (!content.trim()) return;
    setBusy("save");
    try {
      const saved = await api.prompts.save(article.id, content, "Manual prompt edit");
      notifications.show({ title: "Prompt version saved", message: `Version ${saved.version_no}`, color: "green" });
      setSelected(saved);
      await refresh();
    } catch (caught) {
      notifyError(caught);
    } finally {
      setBusy(null);
    }
  }

  async function approve() {
    if (!selected) return;
    setBusy("approve");
    try {
      const result = await api.prompts.approve(article.id, selected.id);
      notifications.show({ title: "Prompt approved", message: `Version ${result.version_no} is now active.`, color: "green" });
      setSelected(result);
      await refresh();
    } catch (caught) {
      notifyError(caught);
    } finally {
      setBusy(null);
    }
  }

  async function restore(version: PromptVersion) {
    setBusy(`restore-${version.id}`);
    try {
      const restored = await api.prompts.restore(article.id, version.id);
      notifications.show({ title: "Prompt restored", message: `Created version ${restored.version_no}`, color: "green" });
      setSelected(restored);
      setContent(restored.content);
      await refresh();
    } catch (caught) {
      notifyError(caught);
    } finally {
      setBusy(null);
    }
  }

  if (versionsQuery.loading && !versionsQuery.data) {
    return <Group justify="center" py="xl"><Loader /></Group>;
  }

  return (
    <Grid gutter="lg">
      <Grid.Col span={{ base: 12, md: 4, lg: 3 }}>
        <Card withBorder padding="md">
          <Group justify="space-between" mb="sm">
            <Title order={5}>Versions</Title>
            <Tooltip label="Refresh">
              <Button variant="subtle" size="compact-sm" onClick={() => void versionsQuery.reload()} px={6}>
                <IconRefresh size={15} />
              </Button>
            </Tooltip>
          </Group>
          {approved && (
            <Alert color="green" variant="light" mb="sm" p="xs">
              <Text size="xs" fw={600}>Approved: v{approved.version_no}</Text>
            </Alert>
          )}
          <ScrollArea.Autosize mah={520}>
            <Stack gap="xs">
              {versions.map((version) => (
                <Card
                  key={version.id}
                  withBorder
                  padding="sm"
                  bg={selected?.id === version.id ? "var(--mantine-color-indigo-0)" : undefined}
                  style={{ cursor: "pointer" }}
                  onClick={() => void loadVersion(version)}
                >
                  <Group justify="space-between" mb={4}>
                    <Text fw={600} size="sm">v{version.version_no}</Text>
                    <StatusBadge status={version.status} />
                  </Group>
                  <Text size="xs" c="dimmed">{[version.source, formatDate(version.created_at)].join(" • ")}</Text>
                  <Text size="xs" mt={4}>{truncate(version.content_preview ?? version.content ?? "", 120)}</Text>
                </Card>
              ))}
              {versions.length === 0 && <Text size="sm" c="dimmed">No prompt versions yet.</Text>}
            </Stack>
          </ScrollArea.Autosize>
        </Card>
      </Grid.Col>

      <Grid.Col span={{ base: 12, md: 8, lg: 9 }}>
        <Card withBorder padding="lg" mb="md">
          <Group justify="space-between" mb="sm">
            <Group>
              <Title order={4}>{selected ? `Prompt v${selected.version_no}` : "Compose prompt"}</Title>
              {selected && <StatusBadge status={selected.status} />}
            </Group>
            <Group gap="xs">
              <Button
                variant="light"
                leftSection={<IconWand size={16} />}
                loading={busy === "refine"}
                disabled={!selected || !instructions.trim()}
                onClick={() => void refine()}
              >
                Refine with AI
              </Button>
              <Menu position="bottom-end">
                <Menu.Target>
                  <Button variant="default" leftSection={<IconHistory size={16} />} disabled={!selected}>
                    History
                  </Button>
                </Menu.Target>
                <Menu.Dropdown>
                  {versions.map((version) => (
                    <Menu.Item
                      key={version.id}
                      onClick={() => void restore(version)}
                      disabled={busy === `restore-${version.id}`}
                    >
                      Restore v{version.version_no} ({version.status})
                    </Menu.Item>
                  ))}
                </Menu.Dropdown>
              </Menu>
              <Button
                variant="default"
                leftSection={<IconDeviceFloppy size={16} />}
                loading={busy === "save"}
                disabled={!content.trim()}
                onClick={() => void save()}
              >
                Save as new version
              </Button>
              <Button
                leftSection={<IconCheck size={16} />}
                loading={busy === "approve"}
                disabled={!selected}
                onClick={() => void approve()}
              >
                Approve
              </Button>
            </Group>
          </Group>

          <Tabs defaultValue="editor">
            <Tabs.List mb="sm">
              <Tabs.Tab value="editor">Markdown editor</Tabs.Tab>
              <Tabs.Tab value="preview">Preview</Tabs.Tab>
            </Tabs.List>
            <Tabs.Panel value="editor">
              <Textarea
                classNames={{ input: "markdown-editor" }}
                minRows={18}
                autosize
                maxRows={32}
                value={content}
                onChange={(event) => setContent(event.currentTarget.value)}
                placeholder="Generate a prompt or write one directly. Saving always creates a new immutable version."
              />
              {(busy === "generate" || busy === "refine") && (
                <Group gap="xs" mt={6}>
                  <Loader size="xs" />
                  <Text size="xs" c="dimmed">
                    Streaming — text appears as safety checks clear each segment.
                  </Text>
                </Group>
              )}
              {selected && dirty && busy !== "generate" && busy !== "refine" && (
                <Text size="xs" c="orange" mt={6}>
                  Unsaved changes — saving creates a new version; the selected version stays immutable.
                </Text>
              )}
            </Tabs.Panel>
            <Tabs.Panel value="preview">
              <Card withBorder bg="white" p="md" mah={620} style={{ overflowY: "auto" }}>
                <MarkdownView content={content} />
              </Card>
            </Tabs.Panel>
          </Tabs>
        </Card>

        <Card withBorder padding="lg">
          <Title order={5} mb="sm">Generate or refine</Title>
          <Stack>
            <Select
              label="Starting template"
              data={templates.map((template) => ({ value: String(template.id), label: template.name }))}
              value={templateId}
              onChange={setTemplateId}
              placeholder="Use the server's built-in structure"
              clearable
            />
            <Textarea
              label="Instructions"
              description="For generation, optional extra direction. For refinement, describe the required change."
              minRows={2}
              value={instructions}
              onChange={(event) => setInstructions(event.currentTarget.value)}
            />
            <Group>
              <Button
                leftSection={<IconSparkles size={16} />}
                loading={busy === "generate"}
                onClick={() => void generate()}
              >
                Generate initial prompt
              </Button>
              <Button
                variant="light"
                leftSection={<IconWand size={16} />}
                loading={busy === "refine"}
                disabled={!selected || !instructions.trim()}
                onClick={() => void refine()}
              >
                Refine selected
              </Button>
            </Group>
          </Stack>
        </Card>

        {selected?.analysis && (
          <Card withBorder padding="md" mt="md">
            <Title order={6} mb="xs">Conflict analysis</Title>
            {Array.isArray((selected.analysis as { conflicts?: unknown }).conflicts) &&
            ((selected.analysis as { conflicts: string[] }).conflicts.length > 0) ? (
              <Stack gap="xs">
                {(selected.analysis as { conflicts: string[] }).conflicts.map((conflict, index) => (
                  <Alert key={index} color="orange" variant="light" p="xs">
                    <Text size="sm">{conflict}</Text>
                  </Alert>
                ))}
              </Stack>
            ) : (
              <Text size="sm" c="dimmed">No conflicts detected in the deterministic checks.</Text>
            )}
            {selected.safety_result && (
              <Group mt="sm">
                <Badge variant="light">Safety: {String((selected.safety_result as { decision?: string }).decision ?? "allow")}</Badge>
                <Text size="xs" c="dimmed">
                  {String((selected.safety_result as { reason?: string }).reason ?? "")}
                </Text>
              </Group>
            )}
          </Card>
        )}
      </Grid.Col>
    </Grid>
  );
}
