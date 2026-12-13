import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Alert,
  Anchor,
  Badge,
  Button,
  Card,
  Container,
  Group,
  Loader,
  Select,
  Stack,
  Tabs,
  Text,
  Title,
} from "@mantine/core";
import {
  IconAlertTriangle,
  IconArrowLeft,
  IconBook2,
  IconChartBar,
  IconDownload,
  IconFileText,
  IconFiles,
  IconMessage2,
  IconMicroscope,
  IconShieldCheck,
} from "@tabler/icons-react";
import { Link, useParams } from "react-router-dom";
import { api } from "../../api/client";
import { StatusBadge } from "../../components/Feedback";import { useApi } from "../../lib/useApi";
import { formatDate } from "../../lib/format";
import { OverviewTab } from "./OverviewTab";
import { ArticlesTab } from "./ArticlesTab";
import { PromptTab } from "./PromptTab";
import { ResearchTab } from "./ResearchTab";
import { ArticleTab } from "./ArticleTab";
import { ReviewTab } from "./ReviewTab";
import { UsageTab } from "./UsageTab";
import { SafetyTab } from "./SafetyTab";
import { ExportTab } from "./ExportTab";

export function ProjectPage() {
  const { projectId } = useParams();
  const id = Number(projectId);
  const [activeTab, setActiveTab] = useState<string | null>("articles");
  const [selectedArticleId, setSelectedArticleId] = useState<number | null>(null);

  const projectQuery = useApi(() => api.projects.get(id), [id]);
  const articles = useMemo(() => projectQuery.data?.articles ?? [], [projectQuery.data]);

  useEffect(() => {
    if (articles.length === 0) {
      setSelectedArticleId(null);
      return;
    }
    setSelectedArticleId((current) => {
      if (current && articles.some((article) => article.id === current)) return current;
      return articles[0].id;
    });
  }, [articles]);

  const articleQuery = useApi(
    () => (selectedArticleId ? api.articles.get(selectedArticleId) : Promise.resolve(null)),
    [selectedArticleId],
  );

  const reloadAll = useCallback(async () => {
    await Promise.all([projectQuery.reload(), articleQuery.reload()]);
  }, [projectQuery.reload, articleQuery.reload]);

  if (!Number.isFinite(id)) {
    return <Container py="xl">Invalid project id.</Container>;
  }

  if (projectQuery.loading && !projectQuery.data) {
    return <Group justify="center" py="xl"><Loader /></Group>;
  }

  if (projectQuery.error || !projectQuery.data) {
    return (
      <Container py="xl">
        <Alert color="red" icon={<IconAlertTriangle size={18} />} title="Project not available">
          <Text size="sm">The project could not be loaded. It may have been deleted.</Text>
          <Button mt="md" variant="light" component={Link} to="/">Back to projects</Button>
        </Alert>
      </Container>
    );
  }

  const project = projectQuery.data;
  const article = articleQuery.data;
  const hasArticles = articles.length > 0;

  function requireArticle() {
    return (
      <Alert color="orange" variant="light" icon={<IconAlertTriangle size={18} />}>
        <Text size="sm">
          Add an article to this series first. Then you can generate a prompt, write it, review it,
          and export it here.
        </Text>
        <Button mt="sm" variant="light" onClick={() => setActiveTab("articles")}>
          Go to articles
        </Button>
      </Alert>
    );
  }

  return (
    <Container fluid py="md">
      <Anchor component={Link} to="/" size="sm" mb="sm" display="inline-flex" style={{ alignItems: "center", gap: 4 }}>
        <IconArrowLeft size={14} /> All projects
      </Anchor>
      <Group justify="space-between" align="flex-start" mb="md" wrap="nowrap">
        <Stack gap={4}>
          <Group gap="sm">
            <StatusBadge status={project.status} />
            <Badge variant="outline" color="gray">{project.content_type}</Badge>
            <Badge variant="light" color={project.safety_status === "allow" ? "green" : "orange"}>
              Safety: {project.safety_status}
            </Badge>
            <Badge variant="light" color="indigo">
              {project.article_count ?? articles.length} article{(project.article_count ?? articles.length) === 1 ? "" : "s"}
            </Badge>
            <Badge variant="light" color="green">
              {project.finalized_article_count ?? 0} finalized
            </Badge>
          </Group>
          <Title order={2}>{project.topic}</Title>
          <Text size="sm" c="dimmed">
            {project.technology_stack || "No stack"} • {project.target_audience || "General audience"} • Updated {formatDate(project.last_activity_at)}
          </Text>
        </Stack>
        <Stack gap={6} w={360}>
          <Text size="xs" c="dimmed" tt="uppercase" fw={700}>
            Working on article
          </Text>
          <Select
            placeholder={hasArticles ? "Select an article" : "No articles yet"}
            data={articles.map((item) => ({
              value: String(item.id),
              label: `${item.topic || item.title}${item.status === "finalized" ? " ✓" : ""}`,
            }))}
            value={selectedArticleId ? String(selectedArticleId) : null}
            onChange={(value) => setSelectedArticleId(value ? Number(value) : null)}
            disabled={!hasArticles}
            allowDeselect={false}
            searchable
          />
          <Group gap="xs">
            <Button variant="default" component={Link} to="/settings" leftSection={<IconShieldCheck size={16} />}>
              Model settings
            </Button>
            <Button
              variant="light"
              leftSection={<IconFiles size={16} />}
              onClick={() => setActiveTab("articles")}
            >
              Manage series
            </Button>
          </Group>
        </Stack>
      </Group>

      <Tabs value={activeTab} onChange={setActiveTab} keepMounted={false}>
        <Tabs.List>
          <Tabs.Tab value="articles" leftSection={<IconFiles size={16} />}>
            Articles
            <Badge size="xs" variant="light" ml={6}>{articles.length}</Badge>
          </Tabs.Tab>
          <Tabs.Tab value="overview" leftSection={<IconBook2 size={16} />}>Series overview</Tabs.Tab>
          <Tabs.Tab value="prompt" leftSection={<IconFileText size={16} />}>Prompt</Tabs.Tab>
          <Tabs.Tab value="research" leftSection={<IconMicroscope size={16} />}>Research</Tabs.Tab>
          <Tabs.Tab value="article" leftSection={<IconFileText size={16} />}>Article</Tabs.Tab>
          <Tabs.Tab value="review" leftSection={<IconMessage2 size={16} />}>Review</Tabs.Tab>
          <Tabs.Tab value="usage" leftSection={<IconChartBar size={16} />}>Usage</Tabs.Tab>
          <Tabs.Tab value="safety" leftSection={<IconShieldCheck size={16} />}>Safety</Tabs.Tab>
          <Tabs.Tab value="export" leftSection={<IconDownload size={16} />}>Export</Tabs.Tab>
        </Tabs.List>

        <Tabs.Panel value="articles" pt="md">
          <ArticlesTab
            project={project}
            selectedArticleId={selectedArticleId}
            onSelect={setSelectedArticleId}
            onChanged={() => {
              void projectQuery.reload();
            }}
          />
        </Tabs.Panel>
        <Tabs.Panel value="overview" pt="md">
          <OverviewTab project={project} onChanged={() => void reloadAll()} />
        </Tabs.Panel>
        <Tabs.Panel value="prompt" pt="md">
          {article ? (
            <PromptTab article={article} onChanged={() => void reloadAll()} />
          ) : (
            requireArticle()
          )}
        </Tabs.Panel>
        <Tabs.Panel value="research" pt="md">
          <ResearchTab project={project} onChanged={() => void reloadAll()} />
        </Tabs.Panel>
        <Tabs.Panel value="article" pt="md">
          <ArticleTab
            project={project}
            article={article}
            loading={articleQuery.loading}
            onChanged={() => void reloadAll()}
          />
        </Tabs.Panel>
        <Tabs.Panel value="review" pt="md">
          {article ? (
            <ReviewTab
              project={project}
              article={article}
              onChanged={() => void reloadAll()}
              onOpenArticle={() => setActiveTab("article")}
            />
          ) : (
            requireArticle()
          )}
        </Tabs.Panel>
        <Tabs.Panel value="usage" pt="md">
          <UsageTab project={project} article={article} />
        </Tabs.Panel>
        <Tabs.Panel value="safety" pt="md">
          <SafetyTab project={project} onChanged={() => void reloadAll()} />
        </Tabs.Panel>
        <Tabs.Panel value="export" pt="md">
          {article ? (
            <ExportTab project={project} article={article} onChanged={() => void reloadAll()} />
          ) : (
            requireArticle()
          )}
        </Tabs.Panel>
      </Tabs>
    </Container>
  );
}
