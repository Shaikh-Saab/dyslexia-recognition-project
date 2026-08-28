import type { ReactNode } from "react";
import { Chip } from "../../components/shared/Chip";
import { ConfidenceMeter } from "../../components/shared/ConfidenceMeter";
import { IndicatorBand } from "../../components/shared/IndicatorBand";
import { ResultCard, ResultCardEmptyState, type ResultCardData } from "../../components/shared/ResultCard";
import { StatTile } from "../../components/shared/StatTile";
import { Trend } from "../../components/shared/Trend";
import type { LLMRiskLevel } from "../../types/assessment";

// TEMPORARY -- step 9 only. Not linked from any nav, real page, or
// production route table; reachable only by typing the URL directly.
// Remove this file and its route in App.tsx at step 11 once every
// component below has been wired into real pages.

const VERDICTS: LLMRiskLevel[] = ["low", "moderate", "high", "insufficient_evidence"];

function mockResult(verdict: LLMRiskLevel, score: number): ResultCardData {
  return {
    id: `00000000-0000-0000-0000-00000000000${VERDICTS.indexOf(verdict)}`,
    reference: "Y4 / 11",
    verdict,
    score,
    confidence: "moderate",
    inputs: ["image"],
    flags: verdict === "high" ? ["low image quality"] : [],
    observations:
      verdict === "insufficient_evidence"
        ? []
        : ["Letter spacing is uneven across the sample.", "Some reversal of b/d observed in short words."],
    limitations: ["Single sample only -- not compared against prior submissions.", "Image resolution was moderate."],
    reviewedAt: null,
    createdAt: new Date().toISOString(),
    submittedByName: "A. Practitioner",
  };
}

const MOCK_TREND = Array.from({ length: 12 }, (_, i) => ({
  label: `Week ${i + 1}`,
  value: Math.round(Math.sin(i / 2) * 4 + 5 + i * 0.3),
}));

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-4 border-b border-line-soft pb-10">
      <h2 className="text-heading-section font-bold text-ink">{title}</h2>
      {children}
    </section>
  );
}

function StateLabel({ children }: { children: ReactNode }) {
  return <p className="eyebrow mb-2">{children}</p>;
}

export function ComponentGallery() {
  return (
    <div className="mx-auto flex max-w-[1000px] flex-col gap-10 bg-base px-8 py-10">
      <div className="rounded-control border border-flag bg-flag-dim p-4 text-small text-flag">
        Temporary step 9 gallery. Not part of the app's real navigation -- remove at step 11.
      </div>

      <Section title="Chip">
        <div className="flex flex-wrap gap-2">
          <Chip>neutral</Chip>
          <Chip tone="sig">sig</Chip>
          <Chip tone="pulse">pulse</Chip>
          <Chip tone="flag">flag</Chip>
        </div>
      </Section>

      <Section title="IndicatorBand">
        <div className="flex flex-col gap-4">
          <div>
            <StateLabel>Loading</StateLabel>
            <IndicatorBand score={0} verdict="low" loading />
          </div>
          <div>
            <StateLabel>Zero data (new account)</StateLabel>
            <IndicatorBand score={0} verdict="insufficient_evidence" />
          </div>
          {VERDICTS.map((verdict) => (
            <div key={verdict}>
              <StateLabel>{verdict}</StateLabel>
              <IndicatorBand score={verdict === "insufficient_evidence" ? 0 : 15 + VERDICTS.indexOf(verdict) * 25} verdict={verdict} />
            </div>
          ))}
        </div>
      </Section>

      <Section title="ConfidenceMeter">
        <div className="flex flex-col gap-2">
          <ConfidenceMeter value="low" />
          <ConfidenceMeter value="moderate" />
          <ConfidenceMeter value="high" />
        </div>
      </Section>

      <Section title="StatTile">
        <div className="grid grid-cols-1 gap-[1px] bg-line-soft sm:grid-cols-4">
          <StatTile label="Loading" value={0} caption="—" loading />
          <StatTile label="Submitted" value={0} caption="since Monday (zero data)" />
          <StatTile label="Awaiting review" value={7} caption="in your school" />
          <StatTile label="Quality flags" value={2} caption="sample unusable or degraded" />
        </div>
      </Section>

      <Section title="Trend">
        <div className="flex flex-col gap-6">
          <div>
            <StateLabel>Loading</StateLabel>
            <Trend data={[]} loading />
          </div>
          <div>
            <StateLabel>Empty (zero data)</StateLabel>
            <Trend data={Array.from({ length: 12 }, (_, i) => ({ label: `Week ${i + 1}`, value: 0 }))} />
          </div>
          <div>
            <StateLabel>With data</StateLabel>
            <Trend data={MOCK_TREND} />
          </div>
        </div>
      </Section>

      <Section title="ResultCard">
        <div className="flex flex-col gap-6">
          <div>
            <StateLabel>Loading</StateLabel>
            <ResultCard data={mockResult("low", 20)} loading />
          </div>
          <div>
            <StateLabel>Empty (nothing selected)</StateLabel>
            <ResultCardEmptyState />
          </div>
          {VERDICTS.map((verdict) => (
            <div key={verdict}>
              <StateLabel>{verdict}</StateLabel>
              <ResultCard data={mockResult(verdict, verdict === "insufficient_evidence" ? 0 : 15 + VERDICTS.indexOf(verdict) * 25)} />
            </div>
          ))}
        </div>
      </Section>
    </div>
  );
}
