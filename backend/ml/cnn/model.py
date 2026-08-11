import torch
from torch import nn
from torchvision.models import ResNet18_Weights, resnet18

from ml.config_loader import load_model_config


class HandwritingRiskCNN(nn.Module):
    """ImageNet-pretrained ResNet18 backbone + a fresh classification head.

    The backbone's convolutional weights are pretrained (real, meaningful
    features), but the classification head below is randomly initialized
    and has never been trained on handwriting data. Until `train.py` is run
    against a real labeled dataset, predictions from this model are not
    meaningful — callers must surface `model_status="untrained_backbone"`
    alongside any output from this model.
    """

    def __init__(self, num_classes: int = 3, head_hidden_dim: int = 128, dropout: float = 0.3) -> None:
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

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        features = self.backbone(x)
        return self.head(features)


def build_model(checkpoint_path: str | None = None) -> HandwritingRiskCNN:
    """Builds the model from configs/model_config.yaml, optionally loading trained weights."""
    cfg = load_model_config()["cnn"]
    model = HandwritingRiskCNN(
        num_classes=cfg["num_classes"],
        head_hidden_dim=cfg["head_hidden_dim"],
        dropout=cfg["dropout"],
    )
    if checkpoint_path:
        state_dict = torch.load(checkpoint_path, map_location="cpu")
        model.load_state_dict(state_dict)
    model.eval()
    return model
