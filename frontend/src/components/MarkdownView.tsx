import { Box, TypographyStylesProvider } from "@mantine/core";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

export function MarkdownView({ content }: { content: string }) {
  return (
    <TypographyStylesProvider>
      <Box
        style={{
          fontSize: "var(--mantine-font-size-sm)",
          lineHeight: 1.7,
          overflowWrap: "anywhere",
        }}
      >
        {content.trim() ? (
          <ReactMarkdown remarkPlugins={[remarkGfm]}>{content}</ReactMarkdown>
        ) : (
          <Box c="dimmed">No content yet.</Box>
        )}
      </Box>
    </TypographyStylesProvider>
  );
}
