type AnswerSection = { paths: string[]; paragraphs: string[] }
type AnswerSource = { label: string; page: number }
type AnswerGroup = { source: AnswerSource | null; sections: AnswerSection[] }
type CitationOrder = Record<string, Record<string, number>>

const hierarchyHeading = /^Mục trích dẫn:[ \t]*([^\r\n]*)\r?$/gmu

// Nhận diện nguồn mới ở đầu khối và nguồn nằm cạnh nội dung của tin nhắn cũ.
const pdfCitation = String.raw`\[([^\[\]\r\n]+?\.pdf)[ \t]*,[ \t]*trang[ \t]+(\d+)[ \t]*\]`
const sourceHeading = /^[ \t]*\[([^\r\n]+?\.pdf)[ \t]*,[ \t]*trang[ \t]+(\d+)[ \t]*\][ \t]*\r?$/gimu
const inlineCitation = new RegExp('\\*{0,3}' + pdfCitation + '\\*{0,3}([.,!?;:]?)', 'giu')

// Giữ nhãn hiển thị và số trang riêng để sắp theo số.
function readSource(filename: string, page: string): AnswerSource {
  return { label: '[' + filename.trim() + ', trang ' + page + ']', page: Number(page) }
}

// Gom các đoạn dùng cùng tệp và trang.
function groupAnswer(text: string): AnswerGroup[] {
  const groups = new Map<string, AnswerGroup>()

  function addSection(source: AnswerSource | null, paths: string[], content: string) {
    const paragraph = content.trim()
    if (!paragraph) return

    const key = source?.label.toLowerCase() ?? ''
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
  function addSourceText(source: AnswerSource, content: string) {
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
      addSection(readSource(match[1], match[2]), [], previous)
      from = match.index + match[0].length
    }
    addSection(null, [], content.slice(from))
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
  let source: AnswerSource | null = null
  let from = 0
  for (const match of headings) {
    const content = text.slice(from, match.index)
    if (source) addSourceText(source, content)
    else addLegacyText(content)

    source = readSource(match[1], match[2])
    from = match.index + match[0].length
  }
  if (source) addSourceText(source, text.slice(from))
  else addLegacyText(text.slice(from))

  return [...groups.values()]
}

// Chỉ đổi chỗ các phần có vị trí đã biết, giữ các phần còn lại ở vị trí cũ.
function orderByPosition<T>(items: T[], positionOf: (item: T) => number | undefined): T[] {
  const matches = items.flatMap((item, index) => {
    const position = positionOf(item)
    return typeof position === 'number' ? [{ item, index, position }] : []
  })
  const slots = matches.map(({ index }) => index)
  const sorted = matches.sort((first, second) => first.position - second.position)
  const ordered = [...items]
  for (const [index, match] of sorted.entries()) ordered[slots[index]] = match.item
  return ordered
}

// Hiển thị nguồn theo trang, rồi theo vị trí hierarchy.text đã đọc từ Step 04.
export default function ChatAnswer({ messageId, text, citationOrder }: {
  messageId: number; text: string; citationOrder?: CitationOrder
}) {
  const id = 'chat-answer-' + messageId
  const groups = orderByPosition(groupAnswer(text), ({ source }) => source?.page)
  return (
    <div __id={id} className="chat-answer">
      {groups.map(({ source, sections }, index) => {
        const order = source && citationOrder?.[source.label]
        const orderedSections = order ? orderByPosition(sections, ({ paths }) =>
          paths.map((path) => order[path] ?? order[path.replace(/^\[(.*)\]$/u, '$1').trim()])
            .find((position) => typeof position === 'number'),
        ) : sections
        return (
          <div __id={id + '-group-' + index} className="chat-answer-group" key={source?.label ?? ''}>
            {source && <p __id={id + '-source-' + index} className="chat-answer-source"><em __id={id + '-citation-' + index}>{source.label}</em></p>}
            {orderedSections.map(({ paths, paragraphs }, sectionIndex) => {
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
        )
      })}
    </div>
  )
}
