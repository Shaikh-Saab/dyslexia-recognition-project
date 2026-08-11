export type RiskLevel = "low" | "moderate" | "high";

export type ModelStatus = "untrained_backbone" | "pretrained_heuristic" | "fine_tuned";

export interface IndicatorDetail {
  name: string;
  value: number | null;
  contribution: number;
  description: string;
}

export interface DisclaimerBlock {
  text: string;
}

export interface HandwritingAssessmentResponse {
  predicted_class: string;
  risk_level: RiskLevel;
  confidence: number;
  class_probabilities: Record<string, number>;
  indicators: IndicatorDetail[];
  model_status: ModelStatus;
  disclaimer: DisclaimerBlock;
}

export interface TextAssessmentResponse {
  risk_level: RiskLevel;
  confidence: number;
  indicators: IndicatorDetail[];
  embedding_dim: number;
  model_status: ModelStatus;
  disclaimer: DisclaimerBlock;
}

export interface CombinedAssessmentResponse {
  risk_level: RiskLevel;
  confidence: number;
  fusion_explanation: string;
  handwriting: HandwritingAssessmentResponse | null;
  text: TextAssessmentResponse | null;
  disclaimer: DisclaimerBlock;
}

export interface ApiErrorPayload {
  detail: string;
  error_code: string;
}
