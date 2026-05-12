import warnings

try:
    from langchain_core._api.deprecation import LangChainPendingDeprecationWarning
    warnings.simplefilter("ignore", LangChainPendingDeprecationWarning)
except ImportError:
    pass
