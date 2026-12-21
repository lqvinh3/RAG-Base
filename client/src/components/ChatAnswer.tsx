type AnswerSection = { paths: string[]; paragraphs: string[] }
type AnswerGroup = { source: string; sections: AnswerSection[] }

const hierarchyHeading = /^Mục trích dẫn:[ \t]*([^\r\n]*)\r?$/gmu

// Nhận diện nguồn mới ở đầu khối và nguồn nằm cạnh nội dung của tin nhắn cũ.
const pdfCitation = String.raw`\[([^\[\]\r\n]+?\.pdf)[ \t]*,[ \t]*trang[ \t]+(\d+)[ \t]*\]`
const sourceHeading = /^[ \t]*\[([^\r\n]+?\.pdf)[ \t]*,[ \t]*trang[ \t]+(\d+)[ \t]*\][ \t]*\r?$/gimu
const inlineCitation = new RegExp('\\*{0,3}' + pdfCitation + '\\*{0,3}([.,!?;:]?)', 'giu')

// Gom các đoạn dùng cùng tệp và trang theo lần xuất hiện đầu tiên.
function groupAnswer(text: string): AnswerGroup[] {
  const groups = new Map<string, AnswerGroup>()

  function addSection(source: string, paths: string[], content: string) {
    const paragraph = content.trim()
    if (!paragraph) return

    const key = source.toLowerCase()
    const group = groups.get(key) ?? { source, sections: [] }
    const citations = [...new Set(paths.filter(Boolean))]
    const paragraphs = paragraph.split(/\r?\n[ \t]*\r?\n(?:[ \t]*\r?\n)*/u)
    // Tin nhắn cũ có thể lưu các mục liền nhau. Ghép theo thứ tự nếu đủ một mục cho mỗi đoạn.
    const entries = paths.length > 1 && paths.length === paragraphs.length
      ? paths.map((path, index) => ({ paths: path ? [path] : [], paragraph: paragraphs[index] }))
      : [{ paths: citations, paragraph }]

    // Các đoạn cùng chú thích dùng chung một khối.
    for (const entry of entries) {
      const section = group.sections.find((item) => item.paths.join('\n') === entry.paths.join('\n'))
      if (!section) group.sections.push({ paths: entry.paths, paragraphs: [entry.paragraph] })
      else if (!section.paragraphs.includes(entry.paragraph)) section.paragraphs.push(entry.paragraph)
    }
    groups.set(key, group)
  }

  // Mỗi dòng mục mở một đoạn trích dẫn mới trong cùng một nguồn PDF.
  function addSourceText(source: string, content: string) {
    let from = 0
    let paths: string[] = []
    for (const match of content.matchAll(hierarchyHeading)) {
      const paragraph = content.slice(from, match.index).trim()
      if (paragraph) {
        addSection(source, paths, paragraph)
        paths = []
      }
      paths.push(match[1].trim())
      from = match.index + match[0].length
    }
    addSection(source, paths, content.slice(from))
  }

  // Đưa trích dẫn nằm cuối các đoạn đã lưu từ phiên bản cũ lên đầu nhóm.
  function addLegacyText(content: string) {
    let from = 0
    let previous = ''
    for (const match of content.matchAll(inlineCitation)) {
      const passage = content.slice(from, match.index).trim()
      if (passage) previous = passage + match[3]
      addSection('[' + match[1].trim() + ', trang ' + match[2] + ']', [], previous)
      from = match.index + match[0].length
    }
    addSection('', [], content.slice(from))
  }

  // Tin nhắn cũ có thể đặt nguồn trên dòng riêng sau phần nội dung.
  const headings = [...text.matchAll(sourceHeading)]
  const lastHeading = headings.at(-1)
  if (lastHeading && text.slice(0, headings[0].index).trim()
    && !text.slice(lastHeading.index + lastHeading[0].length).trim()) {
    addLegacyText(text)
    return [...groups.values()]
  }

  // Giữ toàn bộ phần văn bản nằm dưới một dòng tên nguồn.
  let source = ''
  let from = 0
  for (const match of headings) {
    const content = text.slice(from, match.index)
    if (source) addSourceText(source, content)
    else addLegacyText(content)

    source = '[' + match[1].trim() + ', trang ' + match[2] + ']'
    from = match.index + match[0].length
  }
  if (source) addSourceText(source, text.slice(from))
  else addLegacyText(text.slice(from))

  return [...groups.values()]
}

// Hiển thị nguồn nhỏ, đậm và nghiêng trên phần nội dung của trợ lý.
export default function ChatAnswer({ messageId, text }: { messageId: number; text: string }) {
  const id = 'chat-answer-' + messageId
  return (
    <div __id={id} className="chat-answer">
      {groupAnswer(text).map(({ source, sections }, index) => (
        <div __id={id + '-group-' + index} className="chat-answer-group" key={source}>
          {source && <p __id={id + '-source-' + index} className="chat-answer-source"><em __id={id + '-citation-' + index}>{source}</em></p>}
          {sections.map(({ paths, paragraphs }, sectionIndex) => {
            const sectionId = id + '-section-' + index + '-' + sectionIndex
            return (
              <div __id={sectionId} className="chat-answer-section" key={sectionId}>
                {paths.map((path, pathIndex) => (
                  <p __id={sectionId + '-hierarchy-' + pathIndex} className="chat-answer-hierarchy" key={path}>{path}</p>
                ))}
                <p __id={sectionId + '-text'} className="chat-answer-text">{paragraphs.join('\n\n')}</p>
              </div>
            )
          })}
        </div>
      ))}
    </div>
  )
}
