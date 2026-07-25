from .cms_only import CMSOnlyAdapter
from .gold_panel import GoldPanelAdapter
from .hotplayer import HotPlayerAdapter
from .golden_api import GoldenAPIAdapter
from .tivipanel import TiviPanelAdapter
from .promax import PromaxAdapter
from .redfoxx import RedfoxxAdapter
from .whatsapp import WhatsAppAdapter


ADAPTER_REGISTRY = {
    'neo4k': CMSOnlyAdapter,
    'goldpanel': GoldPanelAdapter,
    'hotplayer': HotPlayerAdapter,
    'golden_api': GoldenAPIAdapter,
    'tivipanel': TiviPanelAdapter,
    'promax': PromaxAdapter,
    'redfoxx': RedfoxxAdapter,
    'whatsapp': WhatsAppAdapter,
}

def get_adapter_for_provider(provider_instance):
    adapter_class = ADAPTER_REGISTRY.get(provider_instance.adapter_key)
    if not adapter_class:
        raise ValueError(f"No adapter found for key: {provider_instance.adapter_key}")
    return adapter_class(provider=provider_instance)
