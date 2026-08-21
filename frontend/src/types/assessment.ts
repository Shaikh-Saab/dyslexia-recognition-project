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

// Phase 7 (experimental): LLM vision pathway. Deliberately a separate type
// from RiskLevel/ModelStatus above -- insufficient_evidence and
// external_multimodal_ai are LLM-specific and don't apply to the CNN.
export type LLMRiskLevel = "low" | "moderate" | "high" | "insufficient_evidence";

export type LLMConfidence = "low" | "moderate" | "high";

export interface LLMImageQuality {
  adequate: boolean;
  issues: string[];
}

export interface LLMVisionAssessment {
  risk_level: LLMRiskLevel;
  confidence: LLMConfidence;
  risk_score: number;
  observations: string[];
  possible_indicators: string[];
  image_quality: LLMImageQuality;
  limitations: string[];
  model_status: "external_multimodal_ai";
  provider: string;
  model_name: string;
  disclaimer: DisclaimerBlock;
}

// The main flow's result can be either shape, depending on what was
// submitted: an image-only submission goes through /assess/vision
// (LLMVisionAssessment), while a text or image+text submission goes through
// /assess/combined (CombinedAssessmentResponse). Only LLMVisionAssessment
// carries a `provider` field, which is what callers use to tell them apart.
export type AssessmentResult = CombinedAssessmentResponse | LLMVisionAssessment;
