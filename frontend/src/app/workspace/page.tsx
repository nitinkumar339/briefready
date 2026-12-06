import type { Metadata } from "next";
import { WorkspaceClient } from "@/components/workspace/WorkspaceClient";

export const metadata: Metadata = {
  title: "Workspace — BriefReady",
  description:
    "Analyze raw client project requests into verified findings, clarification questions, and structured draft project briefs.",
};

export default function WorkspacePage() {
  return <WorkspaceClient />;
}
