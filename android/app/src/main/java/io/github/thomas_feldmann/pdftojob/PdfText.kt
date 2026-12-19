package io.github.thomas_feldmann.pdftojob

import android.content.Context
import com.tom_roush.pdfbox.android.PDFBoxResourceLoader
import com.tom_roush.pdfbox.contentstream.operator.Operator
import com.tom_roush.pdfbox.cos.COSBase
import com.tom_roush.pdfbox.pdmodel.PDDocument
import com.tom_roush.pdfbox.pdmodel.encryption.InvalidPasswordException
import com.tom_roush.pdfbox.text.PDFTextStripper
import com.tom_roush.pdfbox.text.TextPosition
import java.io.IOException
import java.io.Writer
import java.text.Normalizer
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

const val MAX_PDF_BYTES = 20_000_000
private const val MAX_SECONDS = 30
private val Ligature = Regex("[\uFB00-\uFB06]")

class PdfError(message: String) : Exception(message)

/** Returns the text of a PDF file. The file is only read in memory. */
suspend fun pdfText(context: Context, data: ByteArray): String = withContext(Dispatchers.Default) {
    if (!data.decodeToString(0, minOf(5, data.size)).startsWith("%PDF-")) throw PdfError("This is not a PDF file.")
    val text = try {
        PDFBoxResourceLoader.init(context.applicationContext)
        PDDocument.load(data).use { document -> PageReader().also { it.writeText(document, NoWriter) }.pages }.let(::readColumns)
    } catch (e: InvalidPasswordException) {
        throw PdfError("The PDF is protected with a password.")
    } catch (e: Exception) { // Broken files cause many different errors.
        throw PdfError("The PDF cannot be read. It may be damaged.")
    } catch (e: StackOverflowError) {
        throw PdfError("The PDF cannot be read. It may be damaged.")
    } catch (e: OutOfMemoryError) {
        throw PdfError("The PDF is too large for this phone.")
    }
    if (!hasText(text)) throw PdfError("The PDF contains no text. It is probably a scan.")
    text
}

/** Collects the letters of every page with their places. */
private class PageReader : PDFTextStripper() {
    val pages = mutableListOf<Page>()
    private val end = System.nanoTime() + MAX_SECONDS * 1_000_000_000L

    init {
        endPage = MAX_PAGES
        setShouldSeparateByBeads(false)
    }

    override fun processOperator(operator: Operator?, operands: MutableList<COSBase>?) {
        if (System.nanoTime() > end) throw IOException("too slow")
        super.processOperator(operator, operands)
    }

    override fun operatorException(operator: Operator?, operands: MutableList<COSBase>?, e: IOException?) {
        if (System.nanoTime() > end) throw IOException("too slow")
        super.operatorException(operator, operands, e)
    }

    override fun writePage() {
        val glyphs = charactersByArticle.flatten().map {
            Glyph(Ligature.replace(it.unicode ?: "") { x -> Normalizer.normalize(x.value, Normalizer.Form.NFKC) },
                it.xDirAdj.toDouble(), it.yDirAdj.toDouble(), it.widthDirAdj.toDouble(), height(it))
        }
        val box = currentPage.cropBox
        pages += Page((if (currentPage.rotation % 180 == 0) box.width else box.height).toDouble(), toLines(glyphs))
    }

    private fun height(x: TextPosition) = x.yScale.toDouble().takeIf { it > 1 } ?: x.heightDir.toDouble().coerceAtLeast(1.0)
}

private object NoWriter : Writer() {
    override fun write(text: CharArray, from: Int, count: Int) {}
    override fun flush() {}
    override fun close() {}
}
