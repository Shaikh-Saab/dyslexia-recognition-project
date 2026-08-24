import type { CarouselItem } from "../components/ui/carousel/circular-carousel";

export const HOME_SHOWCASE_ITEMS: CarouselItem[] = [
  {
    id: "purpose",
    tag: "Purpose",
    title: "What this is",
    description:
      "An AI-assisted preliminary screening tool that analyses handwriting and writing samples for potential indicators associated with dyslexia and ADHD.",
  },
  {
    id: "who",
    tag: "Who it's for",
    title: "Teachers, parents, and support staff",
    description:
      "Built for teachers, parents, and school support staff who want an early signal about which students may benefit from a professional evaluation.",
  },
  {
    id: "how",
    tag: "How it works",
    title: "Submit a sample",
    description:
      "Submit a photo of handwriting, a typed writing sample, or both. A multimodal AI model reviews the sample and returns a structured preliminary summary.",
  },
  {
    id: "what-you-get",
    tag: "What you get",
    title: "A preliminary indicator",
    description:
      "A preliminary, uncalibrated risk indicator with model confidence, written observations, and an explicit list of the limitations behind that result.",
  },
  {
    id: "privacy",
    tag: "Privacy",
    title: "Not stored by default",
    description:
      "Uploaded samples are processed in memory to generate your result and are not stored by default.",
  },
  {
    id: "limits",
    tag: "Its limits",
    title: "Not a diagnosis",
    description:
      "This is not a medical or clinical diagnosis. Results are an early indicator only — always consult a qualified educational psychologist or medical professional for a formal evaluation.",
  },
];
