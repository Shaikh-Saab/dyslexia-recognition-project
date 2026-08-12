import torch
from torch import nn
from transformers import AutoModelForImageClassification

from ml.config_loader import load_model_config


class HandwritingRiskModel(nn.Module):
    """Pretrained Hugging Face vision classifier (default: Swin-Tiny) + its
    built-in classification head, re-initialized for `num_classes`.

    The backbone's weights are pretrained (real, meaningful features). By
    default (`freeze_backbone=True` in configs/model_config.yaml) the backbone
    is frozen and only the head is trained -- the dataset this project trains
    on (~250 images) is far too small to fully fine-tune the whole backbone
    without overfitting, so it is used purely as a fixed feature extractor,
    per the project's transfer-learning requirement.

    Before `train.py` has been run against a real labeled dataset, the head is
    randomly initialized and predictions are not meaningful -- callers must
    surface `model_status="untrained_backbone"` in that case. After training,
    callers should surface `model_status="fine_tuned"`.
    """

    def __init__(
        self,
        num_classes: int = 2,
        freeze_backbone: bool = True,
        hf_checkpoint: str = "microsoft/swin-tiny-patch4-window7-224",
    ) -> None:
        super().__init__()
        self.hf_model = AutoModelForImageClassification.from_pretrained(
            hf_checkpoint, num_labels=num_classes, ignore_mismatched_sizes=True
        )

        self.freeze_backbone = freeze_backbone
        if freeze_backbone:
            for name, param in self.hf_model.named_parameters():
                if "classifier" not in name:
                    param.requires_grad = False

    def train(self, mode: bool = True) -> "HandwritingRiskModel":
        super().train(mode)
        if self.freeze_backbone:
            # Keep frozen submodules (e.g. LayerNorm running behavior, internal
            # dropout) fixed even while the head is in train mode.
            for name, module in self.hf_model.named_children():
                if name != "classifier":
                    module.eval()
        return self

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # No explicit no_grad() needed for the frozen part: autograd already
        # skips gradient tracking for parameters with requires_grad=False, so
        # this correctly trains only the classifier head without severing its
        # own gradient (a manual no_grad() around the whole call would do that).
        return self.hf_model(pixel_values=x).logits

    def trainable_parameters(self):
        return (p for p in self.parameters() if p.requires_grad)


def build_model(checkpoint_path: str | None = None) -> HandwritingRiskModel:
    """Builds the model from configs/model_config.yaml, optionally loading trained weights."""
    cfg = load_model_config()["cnn"]
    model = HandwritingRiskModel(
        num_classes=cfg["num_classes"],
        freeze_backbone=cfg.get("freeze_backbone", True),
        hf_checkpoint=cfg["hf_checkpoint"],
    )
    if checkpoint_path:
        state_dict = torch.load(checkpoint_path, map_location="cpu")
        model.load_state_dict(state_dict)
    model.eval()
    return model
