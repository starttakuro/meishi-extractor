import fitz  # PyMuPDF


def process_uploaded_file(uploaded_file):
      file_bytes = uploaded_file.read()
      name = uploaded_file.name.lower()
      if name.endswith(".pdf"):
                return _pdf_to_images(file_bytes)
elif name.endswith((".jpg", ".jpeg")):
        return [(file_bytes, "image/jpeg")]
else:
        return [(file_bytes, "image/png")]


def _pdf_to_images(pdf_bytes):
      results = []
      doc = fitz.open(stream=pdf_bytes, filetype="pdf")
      for page_num in range(len(doc)):
                page = doc[page_num]
                mat = fitz.Matrix(2.0, 2.0)
                pix = page.get_pixmap(matrix=mat)
                results.append((pix.tobytes("png"), "image/png"))
            doc.close()
    return results
