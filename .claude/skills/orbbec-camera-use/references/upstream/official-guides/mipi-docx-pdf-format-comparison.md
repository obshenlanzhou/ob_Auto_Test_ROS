# GMSL board guide: PDF and DOCX references

The pinned MIPI driver commit `931a2d2414a0ac1afc959c6b125b2208c153d235` provides an English and a Chinese guide in both PDF and DOCX formats.

- English: [PDF](<https://raw.githubusercontent.com/orbbec/MIPI_Camera_Platform_Driver/931a2d2414a0ac1afc959c6b125b2208c153d235/doc/GMSL%20Camera%20Board%20Hardware%20Design%20Guide.pdf>) · [DOCX reference](https://raw.githubusercontent.com/orbbec/MIPI_Camera_Platform_Driver/931a2d2414a0ac1afc959c6b125b2208c153d235/doc/GMSL%20Camera%20Board%20Hardware%20Design%20Guide.docx)
- Chinese: [PDF](<https://raw.githubusercontent.com/orbbec/MIPI_Camera_Platform_Driver/931a2d2414a0ac1afc959c6b125b2208c153d235/doc/%E8%A7%A3%E4%B8%B2%E6%9D%BF%E7%A1%AC%E4%BB%B6%E8%AE%BE%E8%AE%A1%E6%8C%87%E5%8D%97.pdf>) · [DOCX reference](https://raw.githubusercontent.com/orbbec/MIPI_Camera_Platform_Driver/931a2d2414a0ac1afc959c6b125b2208c153d235/doc/%E8%A7%A3%E4%B8%B2%E6%9D%BF%E7%A1%AC%E4%BB%B6%E8%AE%BE%E8%AE%A1%E6%8C%87%E5%8D%97.docx)

For each language, every nonempty DOCX paragraph longer than 14 characters, including table-cell paragraphs, was found in the corresponding PDF extracted text after whitespace normalization (English 35/35; Chinese 25/25). This check found no additional long paragraph; it does not establish complete semantic, table-layout, short-label, figure or visual equivalence. Each DOCX contains one table and two drawings; consult the original visual material when physical wiring matters.

The local DOCX references retain the document content and remove only the `lastModifiedBy` identifier from Office core properties. The sources manifest records the original Git blob and SHA-256 and the prepared file SHA-256. Hardware applicability and correct wiring must be verified for the target board.
