import torch
from torch import nn
from torchvision.models import ResNet18_Weights, resnet18

from ml.config_loader import load_model_config


class HandwritingRiskCNN(nn.Module):
    """ImageNet-pretrained ResNet18 backbone + a classification head.

    The backbone's convolutional weights are pretrained (real, meaningful
    features). By default (`freeze_backbone=True` in configs/model_config.yaml)
    the backbone is frozen and only the head is trained -- the dataset this
    project trains on (~250 images) is far too small to fully fine-tune all of
    ResNet18 without overfitting, so the backbone is used purely as a fixed
    feature extractor, per the project's transfer-learning requirement.

    Before `train.py` has been run against a real labeled dataset, the head is
    randomly initialized and predictions are not meaningful -- callers must
    surface `model_status="untrained_backbone"` in that case. After training,
    callers should surface `model_status="fine_tuned"`.
    """

    def __init__(
        self,
        num_classes: int = 2,
        head_hidden_dim: int = 128,
        dropout: float = 0.3,
        freeze_backbone: bool = True,
    ) -> None:
        super().__init__()
        backbone = resnet18(weights=ResNet18_Weights.DEFAULT)
        in_features = backbone.fc.in_features
        backbone.fc = nn.Identity()
        self.backbone = backbone
        self.head = nn.Sequential(
            nn.Linear(in_features, head_hidden_dim),
            nn.ReLU(inplace=True),
            nn.Dropout(dropout),
            nn.Linear(head_hidden_dim, num_classes),
        )

        self.freeze_backbone = freeze_backbone
        if freeze_backbone:
            for param in self.backbone.parameters():
                param.requires_grad = False

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        if self.freeze_backbone:
            self.backbone.eval()  # keep frozen BatchNorm running stats fixed even if the head is in train mode
            with torch.no_grad():
                features = self.backbone(x)
        else:
            features = self.backbone(x)
        return self.head(features)

    def trainable_parameters(self):
        return (p for p in self.parameters() if p.requires_grad)


def build_model(checkpoint_path: str | None = None) -> HandwritingRiskCNN:
    """Builds the model from configs/model_config.yaml, optionally loading trained weights."""
    cfg = load_model_config()["cnn"]
    model = HandwritingRiskCNN(
        num_classes=cfg["num_classes"],
        head_hidden_dim=cfg["head_hidden_dim"],
        dropout=cfg["dropout"],
        freeze_backbone=cfg.get("freeze_backbone", True),
    )
    if checkpoint_path:
        state_dict = torch.load(checkpoint_path, map_location="cpu")
        model.load_state_dict(state_dict)
    model.eval()
    return model
