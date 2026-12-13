import { useState } from "react";
import {
  Alert,
  Badge,
  Button,
  Card,
  Group,
  Modal,
  Stack,
  Table,
  Text,
  Textarea,
  TextInput,
  Title,
} from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { IconFileText, IconInfoCircle, IconPlus, IconTrash } from "@tabler/icons-react";
import { api } from "../../api/client";
import type { ArticleSummary, Project } from "../../api/types";
import { notifyError, StatusBadge } from "../../components/Feedback";
import { formatDate } from "../../lib/format";

export function ArticlesTab({
  project,
  selectedArticleId,
  onSelect,
  onChanged,
}: {
  project: Project;
  selectedArticleId: number | null;
  onSelect: (articleId: number) => void;
  onChanged: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [topic, setTopic] = useState("");
  const [brief, setBrief] = useState("");
  const [busy, setBusy] = useState<string | null>(null);

  const articles: ArticleSummary[] = project.articles ?? [];

  async function createArticle() {
    if (topic.trim().length < 3) {
      notifications.show({
        title: "Topic required",
        message: "Give the article a topic of at least 3 characters.",
        color: "orange",
      });
      return;
    }
    setBusy("create");
    try {
      const created = await api.articles.create(project.id, {
        topic: topic.trim(),
        brief: brief.trim(),
      });
      notifications.show({
        title: "Article added",
        message: created.topic,
        color: "green",
      });
      setOpen(false);
      setTopic("");
      setBrief("");
      onSelect(created.id);
      onChanged();
    } catch (caught) {
      notifyError(caught);
    } finally {
      setBusy(null);
    }
  }

  async function deleteArticle(article: ArticleSummary) {
    setBusy(`delete-${article.id}`);
    try {
      await api.articles.remove(article.id);
      notifications.show({ title: "Article removed", message: article.topic, color: "green" });
      onChanged();
    } catch (caught) {
      notifyError(caught);
    } finally {
      setBusy(null);
    }
  }

  return (
    <Stack>
      <Alert color="blue" variant="light" icon={<IconInfoCircle size={18} />}>
        <Text size="sm">
          This project is a series. Add each article you want to write under it. Each article keeps its
          own prompt, outline, versions, review, final status, and export.
        </Text>
      </Alert>

      <Card withBorder padding="lg">
        <Group justify="space-between" mb="md">
          <div>
            <Title order={4}>Articles in this series</Title>
            <Text size="sm" c="dimmed">
              {articles.length} article{articles.length === 1 ? "" : "s"} ·{" "}
              {articles.filter((item) => item.status === "finalized").length} finalized
            </Text>
          </div>
          <Button leftSection={<IconPlus size={16} />} onClick={() => setOpen(true)}>
            Add article
          </Button>
        </Group>

        {articles.length === 0 ? (
          <Alert color="orange" variant="light">
            <Text size="sm">
              No articles yet. Add the first article to start prompting, generating, reviewing, and
              exporting.
            </Text>
          </Alert>
        ) : (
          <Table.ScrollContainer minWidth={720}>
            <Table striped highlightOnHover>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>Article</Table.Th>
                  <Table.Th>Status</Table.Th>
                  <Table.Th>Prompt</Table.Th>
                  <Table.Th>Words</Table.Th>
                  <Table.Th>Updated</Table.Th>
                  <Table.Th />
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {articles.map((article) => {
                  const selected = article.id === selectedArticleId;
                  return (
                    <Table.Tr
                      key={article.id}
                      bg={selected ? "var(--mantine-color-indigo-0)" : undefined}
                      style={{ cursor: "pointer" }}
                      onClick={() => onSelect(article.id)}
                    >
                      <Table.Td>
                        <Group gap={8}>
                          <IconFileText size={16} />
                          <Stack gap={0}>
                            <Text size="sm" fw={selected ? 700 : 500}>
                              {article.topic || article.title}
                            </Text>
                            <Text size="xs" c="dimmed" lineClamp={1}>
                              {article.brief || article.title}
                            </Text>
                          </Stack>
                        </Group>
                      </Table.Td>
                      <Table.Td>
                        <StatusBadge status={article.status} />
                      </Table.Td>
                      <Table.Td>
                        {article.approved_prompt_version != null ? (
                          <Badge size="sm" color="green" variant="light">
                            v{article.approved_prompt_version} approved
                          </Badge>
                        ) : (
                          <Badge size="sm" color="gray" variant="light">
                            none
                          </Badge>
                        )}
                      </Table.Td>
                      <Table.Td>{article.word_count.toLocaleString()}</Table.Td>
                      <Table.Td>{formatDate(article.updated_at)}</Table.Td>
                      <Table.Td>
                        <Group gap={4} justify="flex-end">
                          <Button
                            size="compact-xs"
                            variant={selected ? "filled" : "light"}
                            onClick={(event) => {
                              event.stopPropagation();
                              onSelect(article.id);
                            }}
                          >
                            {selected ? "Selected" : "Open"}
                          </Button>
                          <Button
                            size="compact-xs"
                            variant="subtle"
                            color="red"
                            loading={busy === `delete-${article.id}`}
                            onClick={(event) => {
                              event.stopPropagation();
                              void deleteArticle(article);
                            }}
                          >
                            <IconTrash size={14} />
                          </Button>
                        </Group>
                      </Table.Td>
                    </Table.Tr>
                  );
                })}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
        )}
      </Card>

      <Modal opened={open} onClose={() => setOpen(false)} title="Add article to series" size="lg">
        <Stack>
          <TextInput
            label="Article topic"
            description="The specific subject of this one article in the series."
            placeholder="e.g. Service discovery with Consul in .NET"
            required
            value={topic}
            onChange={(event) => setTopic(event.currentTarget.value)}
          />
          <Textarea
            label="Brief (optional)"
            description="What should this article cover? Scope, examples, and what to avoid."
            minRows={4}
            value={brief}
            onChange={(event) => setBrief(event.currentTarget.value)}
          />
          <Group justify="flex-end">
            <Button variant="default" onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button loading={busy === "create"} onClick={() => void createArticle()}>
              Add article
            </Button>
          </Group>
        </Stack>
      </Modal>
    </Stack>
  );
}
