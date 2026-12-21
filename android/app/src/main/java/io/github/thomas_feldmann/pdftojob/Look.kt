@file:OptIn(ExperimentalMaterial3Api::class)

package io.github.thomas_feldmann.pdftojob

// White paper, black ink and one text marker, like the web page. Yellow always means: this fits your CV, or look here.

import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.wrapContentWidth
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.LocalTextStyle
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.ProvideTextStyle
import androidx.compose.material3.Shapes
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.em
import androidx.compose.ui.unit.sp

internal val Ink = Color(0xFF141414)
internal val Marker = Color(0xFFFFE53B)

// secondaryContainer is the text marker, surfaceContainerLow the desk below the paper.
private val Light = lightColorScheme(
    primary = Ink, onPrimary = Color.White, secondaryContainer = Marker, onSecondaryContainer = Ink, tertiary = Color(0xFF1A3FC4),
    background = Color.White, surface = Color.White, onBackground = Ink, onSurface = Ink, onSurfaceVariant = Color(0xFF595959),
    surfaceContainerLow = Color(0xFFECECEC), surfaceContainer = Color.White, surfaceContainerHigh = Color.White, surfaceContainerHighest = Color.White,
    outline = Color(0xFF858585), outlineVariant = Color(0xFFD4D4D4), error = Color(0xFFA32A00), onError = Color.White,
    inverseSurface = Ink, inverseOnSurface = Color.White,
)
private val Dark = darkColorScheme(
    primary = Color(0xFFF1F1F1), onPrimary = Color(0xFF1F1F1F), secondaryContainer = Color(0xFFF0D629), onSecondaryContainer = Ink, tertiary = Color(0xFFA5B8FF),
    background = Color(0xFF1F1F1F), surface = Color(0xFF1F1F1F), onBackground = Color(0xFFF1F1F1), onSurface = Color(0xFFF1F1F1), onSurfaceVariant = Color(0xFFB0B0B0),
    surfaceContainerLow = Color(0xFF121212), surfaceContainer = Color(0xFF2A2A2A), surfaceContainerHigh = Color(0xFF2A2A2A), surfaceContainerHighest = Color(0xFF2A2A2A),
    outline = Color(0xFF808080), outlineVariant = Color(0xFF3B3B3B), error = Color(0xFFFFAB8A), onError = Ink,
    inverseSurface = Color(0xFFF1F1F1), inverseOnSurface = Ink,
)

private val Grotesk = FontFamily(
    Font(R.font.grotesk_regular, FontWeight.Normal), Font(R.font.grotesk_semibold, FontWeight.SemiBold), Font(R.font.grotesk_extrabold, FontWeight.ExtraBold),
)

private fun style(size: Int, line: Int, weight: FontWeight = FontWeight.Normal, spacing: Double = 0.0) =
    TextStyle(fontFamily = Grotesk, fontSize = size.sp, lineHeight = line.sp, fontWeight = weight, letterSpacing = spacing.em)

private val Type = Typography(
    displaySmall = style(38, 41, FontWeight.ExtraBold, -0.03),
    headlineSmall = style(27, 32, FontWeight.ExtraBold, -0.02),
    titleLarge = style(19, 24, FontWeight.ExtraBold, -0.01),
    titleMedium = style(18, 23, FontWeight.SemiBold),
    bodyLarge = style(16, 24), bodyMedium = style(15, 22), bodySmall = style(14, 20),
    labelLarge = style(16, 20, FontWeight.SemiBold), labelMedium = style(14, 18), labelSmall = style(13, 16),
)

private val Corner = RoundedCornerShape(3.dp)

@Composable
internal fun Look(content: @Composable () -> Unit) = MaterialTheme(
    if (isSystemInDarkTheme()) Dark else Light, shapes = Shapes(Corner, Corner, Corner, Corner, Corner), typography = Type, content = content,
)

/** The title bar with a line of ink below it. */
@Composable
internal fun Bar(title: String, back: (() -> Unit)? = null, actions: @Composable RowScope.() -> Unit = {}) = Column {
    val paper = MaterialTheme.colorScheme.surface
    TopAppBar(
        title = {
            if (back != null) Text(title) else Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                Image(painterResource(R.drawable.sheet), null, Modifier.size(28.dp))
                Text(title)
            }
        },
        navigationIcon = { if (back != null) LinkButton(back) { Text("Back") } }, actions = actions,
        colors = TopAppBarDefaults.topAppBarColors(containerColor = paper, scrolledContainerColor = paper),
    )
    HorizontalDivider(color = MaterialTheme.colorScheme.onSurface)
}

/** The most important button of a screen. */
@Composable
internal fun InkButton(click: () -> Unit, modifier: Modifier = Modifier, enabled: Boolean = true, content: @Composable RowScope.() -> Unit) =
    Button(click, modifier, enabled, Corner, contentPadding = PaddingValues(20.dp, 12.dp), content = content)

@Composable
internal fun EdgeButton(click: () -> Unit, modifier: Modifier = Modifier, enabled: Boolean = true, content: @Composable RowScope.() -> Unit) = OutlinedButton(
    click, modifier, enabled, Corner, ButtonDefaults.outlinedButtonColors(MaterialTheme.colorScheme.surface, MaterialTheme.colorScheme.onSurface),
    border = BorderStroke(1.dp, if (enabled) MaterialTheme.colorScheme.onSurface else MaterialTheme.colorScheme.outlineVariant),
    contentPadding = PaddingValues(16.dp, 12.dp), content = content,
)

/** A button that looks like a link. */
@Composable
internal fun LinkButton(click: () -> Unit, modifier: Modifier = Modifier, enabled: Boolean = true, padding: PaddingValues = PaddingValues(12.dp, 8.dp), content: @Composable RowScope.() -> Unit) =
    TextButton(click, modifier, enabled, Corner, contentPadding = padding) {
        ProvideTextStyle(LocalTextStyle.current.copy(textDecoration = TextDecoration.Underline)) { content() }
    }

@Composable
internal fun Stars(count: Int) {
    val rest = SpanStyle(MaterialTheme.colorScheme.outlineVariant)
    Text(
        buildAnnotatedString {
            append("★".repeat(count))
            withStyle(rest) { append("★".repeat(5 - count)) }
        },
        Modifier.clearAndSetSemantics { contentDescription = "$count of 5 stars" }, letterSpacing = 0.05.em, maxLines = 1,
    )
}

/** The text with the marker over these words. */
@Composable
internal fun marked(text: String, words: List<String>, marker: Color = MaterialTheme.colorScheme.secondaryContainer): AnnotatedString = buildAnnotatedString {
    append(text)
    for (place in marks(text, words)) addStyle(SpanStyle(Ink, background = marker), place.first, place.last + 1)
}

/** Text lines that are too long are hard to read. In landscape and on tablets the column stays at most 720 dp wide, in the middle. */
fun Modifier.readable() = fillMaxWidth().wrapContentWidth(Alignment.CenterHorizontally).widthIn(max = 720.dp).fillMaxWidth()
