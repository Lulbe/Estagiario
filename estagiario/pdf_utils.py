# estagiario/pdf_utils.py

from .ocr_utils import extract_text_from_pdf_with_requests # <--- ALTERADO para a nova função

def extract_text_from_pdf(path: str, lang: str = "por", log_callback=print) -> str:
    """
    Extrai texto de um PDF usando a API Gemini através da biblioteca 'requests'.
    'lang' é ignorado pois o Gemini lida com o idioma.
    """
    # Passamos o log_callback para a função de extração para logs mais detalhados
    text = extract_text_from_pdf_with_requests(path, log_callback=log_callback)
    
    if text and text.strip():
        return text.strip()
    else:
        return ""

