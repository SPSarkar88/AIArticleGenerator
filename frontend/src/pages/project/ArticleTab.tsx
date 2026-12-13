import { useEffect, useMemo, useState } from "react";
import {
  Alert,
  Badge,
  Button,
  Card,
  Grid,
  Group,
  Loader,
  Modal,
  ScrollArea,
  Select,
  Stack,
  Tabs,
  Text,
  Textarea,
  TextInput,
  Title,
} from "@mantine/core";
import { notifications } from "@mantine/notifications";
import {
  IconCheck,
  IconDeviceFloppy,
  IconDownload,
  IconRefresh,
  IconSparkles,
  IconWand,
} from "@tabler/icons-react";
import { api } from "../../api/client";
import type { Article, ArticleVersion, Project } from "../../api/types";
import { MarkdownView } from "../../components/MarkdownView";
import { notifyError, StatusBadge } from "../../components/Feedback";
import { useApi } from "../../lib/useApi";
import { formatDate, stripFrontmatter, truncate } from "../../lib/format";

function trimToCodePoints(text: string, keep: number): string {
  return Array.from(text).slice(0, Math.max(0, keep)).join("");
}

export function ArticleTab({
  article,
  loading,
  onChanged,
}: {
  project: Project;
  article: Article | null;
  loading: boolean;
  onChanged: () => void;
}) {
  const [content, setContent] = useState("");
  const [title, setTitle] = useState("");
  const [outline, setOutline] = useState("");
  const [instructions, setInstructions] = useState("");
  const [sectionHeading, setSectionHeading] = useState<string | null>(null);
  const [sectionInstructions, setSectionInstructions] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [regenerateOpen, setRegenerateOpen] = useState(false);
  const [versionPreview, setVersionPreview] = useState<ArticleVersion | null>(null);
  const [streamingText, setStreamingText] = useState("");
  const [stageMessage, setStageMessage] = useState<string | null>(null);
  // Articles open in rendered Markdown preview; editing is one tab away.
  const [activeTab, setActiveTab] = useState("preview");

  const versionsQuery = useApi(
    () => (article ? api.articles.versions(article.id) : Promise.resolve({ items: [], total: 0 })),
    [article?.id, article?.current_version_id],
  );

  useEffect(() => {
    if (article) {
      setContent(article.content);
      setTitle(article.title);
      setOutline(article.outline);
      setActiveTab("preview");
    }
  }, [article]);

  const versions = versionsQuery.data?.items ?? [];
  const sections = article?.sections ?? [];
  const dirty = article ? content !== article.content || title !== article.title || outline !== article.outline : false;
  const wordCount = useMemo(
    () => stripFrontmatter(content).split(/\s+/).filter(Boolean).length,
    [content],
  );

  async function generateOutline() {
    if (!article) return;
    setBusy("outline");
    try {
      const result = await api.articles.outline(article.id, instructions);
      setOutline(result.article.outline);
      notifications.show({ title: "Outline generated", message: "Outline saved to the article.", color: "green" });
      onChanged();
    } catch (caught) {
      notifyError(caught);
    } finally {
      setBusy(null);
    }
  }

  async function generateArticle() {
    if (!article) return;
    const previousContent = content;
    setBusy("generate");
    setStreamingText("");
    setStageMessage(null);
    setActiveTab("markdown");
    if (article) setContent("");
    try {
      const result = await api.articles.generateStream(article.id, instructions, {
        onStage: (stage) => setStageMessage(stage.message || null),
        onDelta: (text) => {
          setStageMessage(null);
          setStreamingText((current) => current + text);
          if (article) setContent((current) => current + text);
        },
        onReset: (keepChars) => {
          setStreamingText((current) => trimToCodePoints(current, keepChars));
          if (article) setContent((current) => trimToCodePoints(current, keepChars));
        },
      });
      setContent(result.article.content);
      setTitle(result.article.title);
      setOutline(result.article.outline);
      setStreamingText("");
      setStageMessage(null);
      const extras = [
        result.article.outline ? "outline" : null,
        result.article.seo_metadata ? "SEO metadata" : null,
      ].filter(Boolean);
      notifications.show({
        title: "Article generated",
        message: `Version ${result.article.version_count} saved${extras.length ? ` with ${extras.join(" and ")}` : ""}. Safety: ${result.safety?.decision ?? "allow"}.`,
        color: "green",
      });
      setInstructions("");
      setActiveTab("preview");
      onChanged();
    } catch (caught) {
      if (article) setContent(previousContent);
      setStreamingText("");
      setStageMessage(null);
      notifyError(caught);
    } finally {
      setBusy(null);
    }
  }

  async function save() {
    if (!article) return;
    setBusy("save");
    try {
      const saved = await api.articles.update(article.id, {
        content,
        title,
        outline,
        version_note: "Manual article edit",
      });
      notifications.show({
        title: "New article version saved",
        message: `Version ${saved.version_count} is now current. Any prior review no longer applies.`,
        color: "green",
      });
      onChanged();
    } catch (caught) {
      notifyError(caught);
    } finally {
      setBusy(null);
    }
  }

  async function regenerateSection() {
    if (!article) return;
    if (!sectionHeading) {
      notifications.show({ title: "Choose a section", message: "Select the section to replace.", color: "orange" });
      return;
    }
    setBusy("regenerate");
    try {
      const result = await api.articles.regenerateSection(article.id, {
        section_heading: sectionHeading,
        instructions: sectionInstructions,
      });
      setContent(result.article.content);
      setSectionInstructions("");
      setRegenerateOpen(false);
      notifications.show({
        title: "Section regenerated",
        message: `A new version was saved. Replace confirmation was explicit.`,
        color: "green",
      });
      onChanged();
    } catch (caught) {
      notifyError(caught);
    } finally {
      setBusy(null);
    }
  }

  async function finalize() {
    if (!article) return;
    setBusy("finalize");
    try {
      await api.articles.finalize(article.id);
      notifications.show({ title: "Article finalized", message: "Export checks are now based on the current version.", color: "green" });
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
        title: result.draft ? "Draft exported" : "Article exported",
        message: result.filename,
        color: "green",
      });
    } catch (caught) {
      notifyError(caught);
    } finally {
      setBusy(null);
    }
  }

  async function restore(version: ArticleVersion) {
    if (!article) return;
    setBusy(`restore-${version.id}`);
    try {
      const restored = await api.articles.restore(article.id, version.id);
      setContent(restored.content);
      notifications.show({ title: "Version restored", message: `Created version ${restored.version_count}.`, color: "green" });
      onChanged();
    } catch (caught) {
      notifyError(caught);
    } finally {
      setBusy(null);
    }
  }

  async function previewVersion(version: ArticleVersion) {
    if (!article) return;
    try {
      const full = await api.articles.version(article.id, version.id);
      setVersionPreview(full);
    } catch (caught) {
      notifyError(caught);
    }
  }

  async function generateMetadata() {
    if (!article) return;
    setBusy("metadata");
    try {
      const result = await api.articles.generateMetadata(article.id, "");
      notifications.show({
        title: "Metadata generated",
        message: `Slug: ${result.metadata.slug ?? "n/a"} • Safety: ${result.safety.decision}`,
        color: "green",
      });
      onChanged();
    } catch (caught) {
      notifyError(caught);
    } finally {
      setBusy(null);
    }
  }

  if (loading && !article) {
    return <Group justify="center" py="xl"><Loader /></Group>;
  }

  if (!article) {
    return (
      <Card withBorder padding="xl">
        <Stack align="center" gap="sm">
          <IconSparkles size={44} color="var(--mantine-color-indigo-6)" />
          <Title order={3}>Generate the first draft</Title>
          <Text c="dimmed" ta="center" maw={680}>
            An approved prompt is required. Generate the complete article directly and the workspace
            will also create a missing outline and SEO metadata. Long articles are continued
            automatically. Every model output is checked before it is stored.
          </Text>
          <Textarea
            w="100%"
            maw={720}
            label="Additional instructions (optional)"
            value={instructions}
            onChange={(event) => setInstructions(event.currentTarget.value)}
          />
          <Group>
            <Button variant="light" loading={busy === "outline"} leftSection={<IconSparkles size={16} />} onClick={() => void generateOutline()}>
              Generate outline
            </Button>
            <Button loading={busy === "generate"} leftSection={<IconSparkles size={16} />} onClick={() => void generateArticle()}>
              Generate full article
            </Button>
          </Group>
          {busy === "generate" && (
            <Card withBorder w="100%" maw={820} p="md" bg="var(--mantine-color-gray-0)">
              <Group gap="xs" mb="xs">
                <Loader size="xs" />
                <Text size="sm" fw={600}>
                  {stageMessage ?? "Streaming draft — moderated text appears as safety checks clear."}
                </Text>
              </Group>
              {streamingText && (
                <ScrollArea.Autosize mah={320}>
                  <Text size="sm" style={{ whiteSpace: "pre-wrap" }}>
                    {streamingText}
                  </Text>
                </ScrollArea.Autosize>
              )}
            </Card>
          )}
        </Stack>
      </Card>
    );
  }

  return (
    <Grid gutter="lg">
      <Grid.Col span={{ base: 12, lg: 9 }}>
        <Card withBorder padding="lg">
          <Group justify="space-between" mb="md">
            <Group>
              <Title order={4}>Article</Title>
              <Badge variant="light">{article.status}</Badge>
              <Badge variant="light" color="gray">{wordCount} words</Badge>
              <Badge variant="light" color="gray">{article.reading_time_minutes} min read</Badge>
              <Badge variant="light" color="indigo">v{article.version_count}</Badge>
            </Group>
            <Group gap="xs">
              <Button variant="subtle" leftSection={<IconRefresh size={16} />} onClick={() => void onChanged()}>
                Refresh
              </Button>
              <Button variant="default" leftSection={<IconDownload size={16} />} loading={busy === "export"} onClick={() => void download()}>
                Export .md
              </Button>
              <Button leftSection={<IconCheck size={16} />} loading={busy === "finalize"} onClick={() => void finalize()}>
                Finalize
              </Button>
            </Group>
          </Group>

          <Tabs value={activeTab} onChange={(value) => setActiveTab(value ?? "preview")}>
            <Tabs.List mb="sm">
              <Tabs.Tab value="preview">Preview</Tabs.Tab>
              <Tabs.Tab value="markdown">Markdown</Tabs.Tab>
              <Tabs.Tab value="outline">Outline</Tabs.Tab>
              <Tabs.Tab value="versions">Versions</Tabs.Tab>
            </Tabs.List>
            <Tabs.Panel value="preview">
              <Stack>
                <Group justify="space-between">
                  <Text size="sm" c="dimmed">
                    Rendered Markdown preview. Switch to Markdown to edit the source.
                  </Text>
                  <Button
                    size="compact-sm"
                    variant="light"
                    leftSection={<IconWand size={14} />}
                    onClick={() => setActiveTab("markdown")}
                  >
                    Edit Markdown
                  </Button>
                </Group>
                <Card
                  withBorder
                  bg="white"
                  p="md"
                  mah={720}
                  style={{ overflowY: "auto" }}
                  className="markdown-preview"
                >
                  {content.trim() ? (
                    <MarkdownView content={content} />
                  ) : (
                    <Text size="sm" c="dimmed">
                      No article content yet. Generate a draft or switch to Markdown to write.
                    </Text>
                  )}
                </Card>
              </Stack>
            </Tabs.Panel>
            <Tabs.Panel value="markdown">
              <Stack>
                <TextInput
                  label="Title"
                  value={title}
                  onChange={(event) => setTitle(event.currentTarget.value)}
                />
                <Textarea
                  classNames={{ input: "markdown-editor" }}
                  label="Markdown content"
                  minRows={20}
                  autosize
                  maxRows={40}
                  value={content}
                  onChange={(event) => setContent(event.currentTarget.value)}
                />
                {busy === "generate" && (
                  <Group gap="xs">
                    <Loader size="xs" />
                    <Text size="xs" c="dimmed">
                      {stageMessage ?? "Streaming — text appears as safety checks clear each segment."}
                    </Text>
                  </Group>
                )}
                {dirty && busy !== "generate" && <Text size="xs" c="orange">Unsaved changes. Saving creates a new version and invalidates reviews tied to the previous version.</Text>}
                <Group>
                  <Button leftSection={<IconDeviceFloppy size={16} />} loading={busy === "save"} onClick={() => void save()}>
                    Save new version
                  </Button>
                  <Button variant="light" leftSection={<IconWand size={16} />} onClick={() => setRegenerateOpen(true)}>
                    Regenerate a section
                  </Button>
                </Group>
              </Stack>
            </Tabs.Panel>
            <Tabs.Panel value="outline">
              <Textarea
                classNames={{ input: "markdown-editor" }}
                minRows={14}
                autosize
                maxRows={30}
                value={outline}
                onChange={(event) => setOutline(event.currentTarget.value)}
              />
              <Button mt="sm" variant="light" leftSection={<IconDeviceFloppy size={16} />} onClick={() => void save()} loading={busy === "save"}>
                Save outline with article
              </Button>
            </Tabs.Panel>
            <Tabs.Panel value="versions">
              <ScrollArea.Autosize mah={520}>
                <Stack gap="xs">
                  {versions.map((version) => (
                    <Card key={version.id} withBorder padding="sm">
                      <Group justify="space-between">
                        <div>
                          <Group gap="xs">
                            <Text fw={600}>v{version.version_no}</Text>
                            <Badge size="sm" variant="light">{version.source}</Badge>
                            {version.id === article.current_version_id && <Badge size="sm" color="green">Current</Badge>}
                          </Group>
                          <Text size="xs" c="dimmed">{version.word_count} words • {formatDate(version.created_at)} • {version.notes}</Text>
                          <Text size="xs" mt={4}>{truncate(version.content_preview, 160)}</Text>
                        </div>
                        <Group gap="xs">
                          <Button size="compact-sm" variant="subtle" onClick={() => void previewVersion(version)}>View</Button>
                          <Button
                            size="compact-sm"
                            variant="light"
                            loading={busy === `restore-${version.id}`}
                            onClick={() => void restore(version)}
                          >
                            Restore
                          </Button>
                        </Group>
                      </Group>
                    </Card>
                  ))}
                </Stack>
              </ScrollArea.Autosize>
            </Tabs.Panel>
          </Tabs>
        </Card>
      </Grid.Col>

      <Grid.Col span={{ base: 12, lg: 3 }}>
        <Stack>
          <Card withBorder padding="md">
            <Title order={5} mb="sm">Generate</Title>
            <Stack gap="sm">
              <Textarea
                label="Additional instructions"
                minRows={2}
                value={instructions}
                onChange={(event) => setInstructions(event.currentTarget.value)}
              />
              <Button variant="light" leftSection={<IconSparkles size={16} />} loading={busy === "outline"} onClick={() => void generateOutline()}>
                Regenerate outline
              </Button>
              <Button leftSection={<IconSparkles size={16} />} loading={busy === "generate"} onClick={() => void generateArticle()}>
                Generate full article
              </Button>
              <Text size="xs" c="dimmed">
                Generating creates a missing outline first, then writes the full article and its SEO
                metadata. Long articles are continued automatically. It creates a new version; a
                fresh independent review is optional.
              </Text>
            </Stack>
          </Card>
          <Card withBorder padding="md">
            <Title order={5} mb="sm">Status</Title>
            <Stack gap={4}>
              <Text size="sm">Status: <StatusBadge status={article.status} /></Text>
              <Text size="sm">Article: {article.status}</Text>
              <Text size="sm">Sections: {sections.length}</Text>
              <Text size="sm">Current version: {article.current_version_id ?? "—"}</Text>
            </Stack>
          </Card>
          <MetadataCard article={article} busy={busy === "metadata"} onGenerate={() => void generateMetadata()} />
        </Stack>
      </Grid.Col>

      <Modal opened={regenerateOpen} onClose={() => setRegenerateOpen(false)} title="Regenerate one section">
        <Stack>
          <Select
            label="Section"
            data={sections.map((section) => section.heading)}
            value={sectionHeading}
            onChange={setSectionHeading}
            searchable
            required
          />
          <Textarea
            label="Instructions"
            minRows={3}
            value={sectionInstructions}
            onChange={(event) => setSectionInstructions(event.currentTarget.value)}
            placeholder="Improve this section while preserving meaning and technical accuracy."
          />
          <Alert color="orange" variant="light">
            This replaces only the selected section and saves a new immutable version. Set up an independent review again afterwards.
          </Alert>
          <Group justify="flex-end">
            <Button variant="default" onClick={() => setRegenerateOpen(false)}>Cancel</Button>
            <Button loading={busy === "regenerate"} onClick={() => void regenerateSection()}>Regenerate section</Button>
          </Group>
        </Stack>
      </Modal>

      <Modal opened={Boolean(versionPreview)} onClose={() => setVersionPreview(null)} title={versionPreview ? `Version ${versionPreview.version_no}` : "Version"} size="xl">
        {versionPreview && (
          <Stack>
            <Group>
              <Badge variant="light">{versionPreview.source}</Badge>
              <Text size="sm" c="dimmed">{formatDate(versionPreview.created_at)}</Text>
            </Group>
            <ScrollArea.Autosize mah={560}>
              <Card withBorder p="md" bg="white">
                <MarkdownView content={versionPreview.content ?? ""} />
              </Card>
            </ScrollArea.Autosize>
            <Group justify="flex-end">
              <Button variant="default" onClick={() => setVersionPreview(null)}>Close</Button>
              <Button
                loading={busy === `restore-${versionPreview.id}`}
                onClick={() => {
                  const value = versionPreview;
                  setVersionPreview(null);
                  void restore(value);
                }}
              >
                Restore this version
              </Button>
            </Group>
          </Stack>
        )}
      </Modal>
    </Grid>
  );
}

function MetadataCard({
  article,
  busy,
  onGenerate,
}: {
  article: Article;
  busy: boolean;
  onGenerate: () => void;
}) {
  const metadata = (article.seo_metadata ?? null) as {
    title?: string;
    meta_description?: string;
    slug?: string;
    keywords?: string[];
    social_title?: string;
  } | null;

  return (
    <Card withBorder padding="md">
      <Group justify="space-between" mb="sm">
        <Title order={5}>SEO metadata</Title>
        <Button
          size="compact-sm"
          variant="light"
          leftSection={<IconSparkles size={14} />}
          loading={busy}
          onClick={onGenerate}
        >
          Generate
        </Button>
      </Group>
      {metadata ? (
        <Stack gap={6}>
          <div>
            <Text size="xs" c="dimmed" tt="uppercase" fw={700}>Title</Text>
            <Text size="sm">{metadata.title || "—"}</Text>
          </div>
          <div>
            <Text size="xs" c="dimmed" tt="uppercase" fw={700}>Description</Text>
            <Text size="sm">{metadata.meta_description || "—"}</Text>
          </div>
          <div>
            <Text size="xs" c="dimmed" tt="uppercase" fw={700}>Slug</Text>
            <Text size="sm" ff="monospace">{metadata.slug || "—"}</Text>
          </div>
          {metadata.keywords && metadata.keywords.length > 0 && (
            <Group gap={4}>
              {metadata.keywords.map((keyword) => (
                <Badge key={keyword} size="xs" variant="outline">{keyword}</Badge>
              ))}
            </Group>
          )}
        </Stack>
      ) : (
        <Text size="sm" c="dimmed">
          No metadata yet. Generation uses the independent metadata task model and is safety checked.
        </Text>
      )}
    </Card>
  );
}
