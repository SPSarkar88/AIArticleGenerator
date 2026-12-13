import { useEffect, useMemo, useState } from "react";
import {
  Alert,
  Badge,
  Button,
  Card,
  Checkbox,
  Divider,
  Grid,
  Group,
  Loader,
  MultiSelect,
  Progress,
  ScrollArea,
  SimpleGrid,
  Stack,
  Text,
  Textarea,
  Title,
} from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { IconCheck, IconMessage2, IconSparkles, IconWand, IconX } from "@tabler/icons-react";
import { api } from "../../api/client";
import type { Article, Project, Review } from "../../api/types";
import { notifyError, StatusBadge } from "../../components/Feedback";
import { useApi } from "../../lib/useApi";
import { formatDate, titleCase } from "../../lib/format";

const FOCUS_AREAS = [
  "technical accuracy",
  "code correctness",
  "architecture consistency",
  "coverage and completeness",
  "readability",
  "repetition",
  "best practices",
  "examples",
  "SEO metadata",
];

const REVIEW_SCORE_AREAS: Array<{ key: string; label: string }> = [
  { key: "technical_accuracy", label: "Technical accuracy" },
  { key: "code_correctness", label: "Code correctness" },
  { key: "architecture_consistency", label: "Architecture consistency" },
  { key: "coverage_completeness", label: "Coverage and completeness" },
  { key: "readability", label: "Readability" },
  { key: "repetition", label: "Repetition" },
  { key: "best_practices", label: "Best practices" },
  { key: "examples", label: "Examples" },
  { key: "seo_metadata", label: "SEO metadata" },
];

export function ReviewTab({
  project,
  article,
  onChanged,
  onOpenArticle,
}: {
  project: Project;
  article: Article | null;
  onChanged: () => void;
  onOpenArticle?: () => void;
}) {
  const reviewsQuery = useApi(
    () => (article ? api.reviews.forArticle(article.id) : Promise.resolve([])),
    [article?.id, article?.current_version_id],
  );
  const [instructions, setInstructions] = useState("");
  const [focus, setFocus] = useState<string[]>([]);
  const [busy, setBusy] = useState<string | null>(null);
  const [streamText, setStreamText] = useState("");
  const [streamStage, setStreamStage] = useState<string | null>(null);
  const [selectedReviewId, setSelectedReviewId] = useState<number | null>(null);
  const [selectedFindings, setSelectedFindings] = useState<number[]>([]);
  const [corrections, setCorrections] = useState<Record<number, string>>({});
  const [versionNote, setVersionNote] = useState("Applied review findings");
  const [rewriteInstructions, setRewriteInstructions] = useState("");
  const [includeRecommendations, setIncludeRecommendations] = useState(false);
  const [lastRewrittenVersionId, setLastRewrittenVersionId] = useState<number | null>(null);

  const reviews = reviewsQuery.data ?? [];
  const selectedReview = useMemo(
    () => reviews.find((review) => review.id === selectedReviewId) ?? reviews[0] ?? null,
    [reviews, selectedReviewId],
  );
  const acceptedFindings = useMemo(
    () =>
      (selectedReview?.findings ?? []).filter(
        (finding) => finding.status === "accepted" || finding.status === "edited",
      ),
    [selectedReview],
  );

  useEffect(() => {
    if (selectedReview) {
      setSelectedFindings([]);
      setCorrections({});
    }
  }, [selectedReview?.id]);

  async function generateReview() {
    if (!article) return;
    setBusy("generate");
    setStreamText("");
    setStreamStage(null);
    try {
      const result = await api.reviews.generateStream(article.id, instructions, focus, {
        onStage: (stage) => {
          setStreamStage(stage.message || null);
          if (stage.stage === "retry") setStreamText("");
        },
        onDelta: (text) => setStreamText((current) => current + text),
      });
      notifications.show({
        title: "Review completed",
        message: `${result.review.findings.length} finding(s). Safety: ${result.safety?.decision ?? "allow"}.`,
        color: "green",
      });
      setInstructions("");
      setSelectedReviewId(result.review.id);
      setStreamText("");
      setStreamStage(null);
      await reviewsQuery.reload();
      onChanged();
    } catch (caught) {
      setStreamText("");
      setStreamStage(null);
      notifyError(caught);
    } finally {
      setBusy(null);
    }
  }

  async function setFindingStatus(review: Review, findingId: number, status: string) {
    setBusy(`finding-${findingId}-${status}`);
    try {
      await api.reviews.updateFinding(review.id, findingId, { status });
      await reviewsQuery.reload();
      onChanged();
    } catch (caught) {
      notifyError(caught);
    } finally {
      setBusy(null);
    }
  }

  async function saveCorrection(review: Review, findingId: number) {
    setBusy(`finding-${findingId}-save`);
    try {
      await api.reviews.updateFinding(review.id, findingId, {
        edited_correction: corrections[findingId] ?? "",
        status: "edited",
      });
      notifications.show({ title: "Correction saved", message: "The finding is marked as edited.", color: "green" });
      await reviewsQuery.reload();
    } catch (caught) {
      notifyError(caught);
    } finally {
      setBusy(null);
    }
  }

  async function applyFindings() {
    if (!selectedReview) return;
    if (selectedFindings.length === 0) {
      notifications.show({ title: "No findings selected", message: "Select at least one finding to apply.", color: "orange" });
      return;
    }
    setBusy("apply");
    try {
      const payloadCorrections: Record<number, string> = {};
      for (const findingId of selectedFindings) {
        if (corrections[findingId] !== undefined) {
          payloadCorrections[findingId] = corrections[findingId];
        }
      }
      const result = await api.reviews.apply(
        selectedReview.id,
        selectedFindings,
        payloadCorrections,
        versionNote,
      );
      notifications.show({
        title: "Findings applied",
        message: `A new article version (${result.article_version_id}) was created. Review it again if you want updated findings.`,
        color: "green",
      });
      setSelectedFindings([]);
      setCorrections({});
      await reviewsQuery.reload();
      onChanged();
    } catch (caught) {
      notifyError(caught);
    } finally {
      setBusy(null);
    }
  }

  async function rewriteArticle() {
    if (!selectedReview) return;
    if (acceptedFindings.length === 0) {
      notifications.show({
        title: "No accepted findings",
        message: "Accept at least one finding (or save an edited correction) before rewriting.",
        color: "orange",
      });
      return;
    }
    setBusy("rewrite");
    try {
      const payloadCorrections: Record<number, string> = {};
      for (const finding of acceptedFindings) {
        if (corrections[finding.id] !== undefined) {
          payloadCorrections[finding.id] = corrections[finding.id];
        }
      }
      const note =
        versionNote.trim() && versionNote.trim() !== "Applied review findings"
          ? versionNote.trim()
          : `Rewrote article from ${acceptedFindings.length} accepted review finding(s)`;
      const result = await api.reviews.rewrite(selectedReview.id, {
        findingIds: acceptedFindings.map((finding) => finding.id),
        corrections: payloadCorrections,
        instructions: rewriteInstructions,
        includeRecommendations,
        versionNote: note,
      });
      setLastRewrittenVersionId(result.article_version_id);
      setRewriteInstructions("");
      setCorrections({});
      notifications.show({
        title: "Article rewritten",
        message: `Version ${result.article.version_count} saved from ${result.applied_finding_ids.length} accepted finding(s). Safety: ${result.safety?.decision ?? "allow"}.`,
        color: "green",
      });
      await reviewsQuery.reload();
      onChanged();
    } catch (caught) {
      notifyError(caught);
    } finally {
      setBusy(null);
    }
  }

  if (!article) {
    return (
      <Alert color="orange" icon={<IconMessage2 size={18} />} title="No article to review">
        Generate or edit an article first. Reviews are tied to one exact, immutable article version.
      </Alert>
    );
  }

  if (reviewsQuery.loading && !reviewsQuery.data) {
    return <Group justify="center" py="xl"><Loader /></Group>;
  }

  return (
    <Grid gutter="lg">
      <Grid.Col span={{ base: 12, lg: 8 }}>
        <Card withBorder padding="lg" mb="md">
          <Group justify="space-between" mb="sm">
            <Title order={4}>Independent review</Title>
            <Group gap="xs">
              {reviews.length > 1 && (
                <Text size="xs" c="dimmed">{reviews.length} historical reviews</Text>
              )}
              <Button leftSection={<IconSparkles size={16} />} loading={busy === "generate"} onClick={() => void generateReview()}>
                Run review
              </Button>
            </Group>
          </Group>
          <Stack>
            <MultiSelect
              label="Focus areas"
              data={FOCUS_AREAS}
              value={focus}
              onChange={setFocus}
              placeholder="Use all standard review categories"
            />
            <Textarea
              label="Reviewer instructions"
              minRows={2}
              value={instructions}
              onChange={(event) => setInstructions(event.currentTarget.value)}
            />
            <Text size="xs" c="dimmed">
              The reviewer receives the exact current version ({article.current_version_id ?? "none"}), then the
              accepted findings from the previous review. Findings for older versions cannot be applied to
              newer content.
            </Text>
            {busy === "generate" && (
              <Card withBorder bg="var(--mantine-color-gray-0)" p="sm">
                <Group gap="xs" mb="xs">
                  <Loader size="xs" />
                  <Text size="sm" fw={600}>
                    {streamStage ??
                      "Streaming reviewer output — the structured review appears when the JSON completes."}
                  </Text>
                </Group>
                {streamText && (
                  <ScrollArea.Autosize mah={220}>
                    <Text size="xs" ff="monospace" style={{ whiteSpace: "pre-wrap" }}>
                      {streamText}
                    </Text>
                  </ScrollArea.Autosize>
                )}
              </Card>
            )}
          </Stack>
        </Card>

        {selectedReview ? (
          <Stack>
            <Card withBorder padding="lg">
              <Group justify="space-between" mb="sm">
                <Group>
                  <Title order={4}>Review #{selectedReview.id}</Title>
                  <StatusBadge status={selectedReview.status} />
                  {selectedReview.article_version_id === article.current_version_id ? (
                    <Badge color="green" variant="light">Current version</Badge>
                  ) : (
                    <Badge color="orange" variant="light">Older version</Badge>
                  )}
                </Group>
                <Text size="xs" c="dimmed">
                  {selectedReview.provider} / {selectedReview.model_identifier} • {formatDate(selectedReview.created_at)}
                </Text>
              </Group>
              <Text size="sm" mb="md">{selectedReview.overall_assessment}</Text>

              <SimpleGrid cols={{ base: 1, sm: 2 }} mb="md">
                {REVIEW_SCORE_AREAS.map(({ key, label }) => {
                  const score = selectedReview.category_scores[key];
                  const hasScore = typeof score === "number";
                  return (
                    <div key={key}>
                      <Group justify="space-between">
                        <Text size="xs">{label}</Text>
                        <Text size="xs" c={hasScore ? "dimmed" : "orange"}>
                          {hasScore ? `${Math.round(score * 100)}%` : "Not scored"}
                        </Text>
                      </Group>
                      <Progress value={hasScore ? score * 100 : 0} size="sm" />
                    </div>
                  );
                })}
                {Object.entries(selectedReview.category_scores)
                  .filter(([category]) => !REVIEW_SCORE_AREAS.some(({ key }) => key === category))
                  .map(([category, score]) => (
                    <div key={category}>
                      <Group justify="space-between">
                        <Text size="xs">{titleCase(category)}</Text>
                        <Text size="xs" c="dimmed">{Math.round(score * 100)}%</Text>
                      </Group>
                      <Progress value={score * 100} size="sm" />
                    </div>
                  ))}
              </SimpleGrid>

              <Grid>
                <Grid.Col span={6}>
                  <Title order={6}>Strengths</Title>
                  {selectedReview.strengths.length ? (
                    <ul>{selectedReview.strengths.map((value, index) => <li key={index}><Text size="sm">{value}</Text></li>)}</ul>
                  ) : <Text size="sm" c="dimmed">None listed.</Text>}
                </Grid.Col>
                <Grid.Col span={6}>
                  <Title order={6}>Missing topics</Title>
                  {selectedReview.missing_topics.length ? (
                    <ul>{selectedReview.missing_topics.map((value, index) => <li key={index}><Text size="sm">{value}</Text></li>)}</ul>
                  ) : <Text size="sm" c="dimmed">None listed.</Text>}
                </Grid.Col>
              </Grid>
              {selectedReview.recommendations.length > 0 && (
                <>
                  <Divider my="sm" />
                  <Title order={6}>Recommendations</Title>
                  <ul>{selectedReview.recommendations.map((value, index) => <li key={index}><Text size="sm">{value}</Text></li>)}</ul>
                </>
              )}
            </Card>

            <Card withBorder padding="lg">
              <Group justify="space-between" mb="sm">
                <Title order={5}>Findings</Title>
                <Group>
                  <Text size="xs" c="dimmed">
                    {acceptedFindings.length} accepted • {selectedFindings.length} selected
                  </Text>
                  <Button variant="default" size="xs" onClick={() => setSelectedFindings(selectedReview.findings.map((finding) => finding.id))}>
                    Select all
                  </Button>
                  <Button variant="subtle" size="xs" onClick={() => setSelectedFindings([])}>Clear</Button>
                </Group>
              </Group>
              <Stack>
                {selectedReview.findings.map((finding) => {
                  const correctionValue = corrections[finding.id] ?? finding.edited_correction ?? finding.suggested_correction;
                  return (
                    <Card key={finding.id} withBorder padding="md">
                      <Group align="flex-start" wrap="nowrap">
                        <Checkbox
                          mt={4}
                          checked={selectedFindings.includes(finding.id)}
                          onChange={(event) =>
                            setSelectedFindings((current) =>
                              event.currentTarget.checked
                                ? [...current, finding.id]
                                : current.filter((value) => value !== finding.id),
                            )
                          }
                        />
                        <Stack gap={6} style={{ flex: 1 }}>
                          <Group>
                            <StatusBadge status={finding.severity} />
                            <Badge variant="outline" color="gray">{titleCase(finding.category)}</Badge>
                            <StatusBadge status={finding.status} />
                            {finding.affected_section && <Text size="xs" c="dimmed">§ {finding.affected_section}</Text>}
                          </Group>
                          <Text size="sm">{finding.explanation}</Text>
                          {finding.original_excerpt && (
                            <Card bg="var(--mantine-color-gray-0)" p="xs">
                              <Text size="xs" c="dimmed" mb={2}>Excerpt</Text>
                              <Text size="xs" ff="monospace">{finding.original_excerpt}</Text>
                            </Card>
                          )}
                          <Textarea
                            label="Correction"
                            minRows={2}
                            value={correctionValue}
                            onChange={(event) =>
                              setCorrections((current) => ({ ...current, [finding.id]: event.currentTarget.value }))
                            }
                          />
                          <Group gap="xs">
                            <Button
                              size="compact-sm"
                              variant="light"
                              leftSection={<IconCheck size={14} />}
                              loading={busy === `finding-${finding.id}-accepted`}
                              onClick={() => void setFindingStatus(selectedReview, finding.id, "accepted")}
                            >
                              Accept
                            </Button>
                            <Button
                              size="compact-sm"
                              variant="light"
                              color="red"
                              leftSection={<IconX size={14} />}
                              loading={busy === `finding-${finding.id}-rejected`}
                              onClick={() => void setFindingStatus(selectedReview, finding.id, "rejected")}
                            >
                              Reject
                            </Button>
                            <Button
                              size="compact-sm"
                              variant="default"
                              loading={busy === `finding-${finding.id}-save`}
                              onClick={() => void saveCorrection(selectedReview, finding.id)}
                            >
                              Save edited correction
                            </Button>
                          </Group>
                        </Stack>
                      </Group>
                    </Card>
                  );
                })}
                {selectedReview.findings.length === 0 && (
                  <Alert color="green" variant="light">No findings were reported for this version.</Alert>
                )}
              </Stack>

              {lastRewrittenVersionId !== null && lastRewrittenVersionId === article.current_version_id && (
                <Alert color="green" variant="light" mt="md" title="Article rewritten from accepted findings">
                  <Group justify="space-between" align="center">
                    <Text size="sm">
                      A new article version ({article.version_count}) was generated from the accepted findings. Review the updated article or finalize when ready.
                    </Text>
                    {onOpenArticle && (
                      <Button size="xs" variant="light" color="green" onClick={onOpenArticle}>
                        View rewritten article
                      </Button>
                    )}
                  </Group>
                </Alert>
              )}

              {selectedReview.article_version_id === article.current_version_id ? (
                <Stack mt="md">
                  <Textarea
                    label="Version note"
                    value={versionNote}
                    onChange={(event) => setVersionNote(event.currentTarget.value)}
                  />
                  <Group justify="flex-end">
                    <Button
                      variant="default"
                      loading={busy === "apply"}
                      disabled={selectedFindings.length === 0 || busy === "rewrite"}
                      onClick={() => void applyFindings()}
                    >
                      Apply selected findings
                    </Button>
                  </Group>

                  {selectedReview.status === "completed" && (
                    <>
                      <Divider my="xs" label="AI rewrite from accepted review" labelPosition="left" />
                      <Text size="xs" c="dimmed">
                        {acceptedFindings.length > 0
                          ? `${acceptedFindings.length} accepted/edited finding(s) will be integrated into a full AI rewrite of the article as a new version.`
                          : "Accept one or more findings above (or save edited corrections) to rewrite the article with AI."}
                      </Text>
                      <Textarea
                        label="Additional rewrite instructions"
                        placeholder="Optional guidance for the rewrite (e.g. keep existing code snippets, expand examples, tighten intro)..."
                        minRows={2}
                        value={rewriteInstructions}
                        onChange={(event) => setRewriteInstructions(event.currentTarget.value)}
                      />
                      <Checkbox
                        label="Also incorporate review recommendations and missing topics"
                        checked={includeRecommendations}
                        onChange={(event) => setIncludeRecommendations(event.currentTarget.checked)}
                      />
                      <Group justify="flex-end">
                        <Button
                          leftSection={<IconWand size={16} />}
                          loading={busy === "rewrite"}
                          disabled={acceptedFindings.length === 0 || busy === "apply"}
                          onClick={() => void rewriteArticle()}
                        >
                          Rewrite article from accepted findings
                        </Button>
                      </Group>
                    </>
                  )}
                </Stack>
              ) : (
                <Alert color="orange" variant="light" mt="md">
                  This review belongs to an older article version. Review the current version before applying findings or rewriting.
                </Alert>
              )}
            </Card>
          </Stack>
        ) : (
          <Card withBorder padding="lg">
            <Text c="dimmed">No reviews yet. Run the independent review when the current version is ready.</Text>
          </Card>
        )}
      </Grid.Col>

      <Grid.Col span={{ base: 12, lg: 4 }}>
        <Card withBorder padding="md">
          <Title order={5} mb="sm">Review history</Title>
          <ScrollArea.Autosize mah={620}>
            <Stack gap="xs">
              {reviews.map((review) => (
                <Card
                  key={review.id}
                  withBorder
                  padding="sm"
                  style={{ cursor: "pointer" }}
                  bg={selectedReview?.id === review.id ? "var(--mantine-color-indigo-0)" : undefined}
                  onClick={() => setSelectedReviewId(review.id)}
                >
                  <Group justify="space-between">
                    <Text fw={600} size="sm">Review #{review.id}</Text>
                    <StatusBadge status={review.status} />
                  </Group>
                  <Text size="xs" c="dimmed">
                    Version {review.article_version_id} • {review.findings.length} findings • {formatDate(review.created_at)}
                  </Text>
                </Card>
              ))}
              {reviews.length === 0 && <Text size="sm" c="dimmed">No reviews yet.</Text>}
            </Stack>
          </ScrollArea.Autosize>
        </Card>
      </Grid.Col>
    </Grid>
  );
}
