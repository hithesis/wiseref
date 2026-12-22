"""Inspect link/structure associations in the real tagged-PDF fixtures.

This is a focused integrity check, not a PDF/UA validator or reading-order audit.
"""
from pypdf.generic import ArrayObject, ContentStream, NameObject, NumberObject


def object_key(value):
    reference = getattr(value, 'indirect_reference', value)
    if hasattr(reference, 'idnum'):
        return reference.idnum, reference.generation
    return id(value)


def children(value):
    if value is None:
        return []
    value = value.get_object() if hasattr(value, 'get_object') else value
    return value if isinstance(value, list) else [value]


def number_tree(node):
    """Read both leaf /Nums and branched /Kids parent trees."""
    node = node.get_object()
    result = {}
    pairs = node.get('/Nums', [])
    assert len(pairs) % 2 == 0, 'Malformed ParentTree /Nums'
    for index in range(0, len(pairs), 2):
        key = int(pairs[index])
        assert key not in result, ('Duplicate ParentTree key', key)
        result[key] = pairs[index + 1]
    for child in node.get('/Kids', []):
        entries = number_tree(child)
        assert not result.keys() & entries.keys(), 'Duplicate branched ParentTree keys'
        result.update(entries)
    return result


def inspect_links(reader):
    root = reader.trailer['/Root']
    assert '/StructTreeRoot' in root, 'PDF has no structure tree'
    tree = root['/StructTreeRoot']
    assert '/ParentTree' in tree, 'Structure tree has no ParentTree'
    parents = number_tree(tree['/ParentTree'])
    roles = tree.get('/RoleMap', {})
    elements = {}

    def role(node):
        value = node.get('/S')
        seen = set()
        while value in roles:
            assert value not in seen, ('Cyclic RoleMap', value)
            seen.add(value)
            value = roles[value]
        return value

    def visit(reference, parent):
        node = reference.get_object()
        if not isinstance(node, dict) or node.get('/Type') != '/StructElem':
            return
        key = object_key(reference)
        assert key not in elements, ('Repeated/cyclic structure element', key)
        assert object_key(node.get('/P')) == object_key(parent), ('Broken structure parent', key)
        elements[key] = node
        for child in children(node.get('/K')):
            if isinstance(child.get_object(), dict):
                visit(child, reference)

    for child in children(tree.get('/K')):
        visit(child, tree)

    pages = {object_key(page): index for index, page in enumerate(reader.pages)}
    mcids = {}
    text_mcids = {}
    for index, page in enumerate(reader.pages):
        found = set()
        text = set()
        stack = []
        content = page.get_contents()
        assert content is not None, ('Empty test page', index)
        for operands, operator in ContentStream(content, reader).operations:
            if operator == b'BMC':
                stack.append(None)
                continue
            if operator == b'BDC':
                properties = operands[1]
                if isinstance(properties, str):
                    properties = page['/Resources'].get('/Properties', {})[properties]
                properties = properties.get_object()
                mcid = int(properties['/MCID']) if '/MCID' in properties else None
                if mcid is not None:
                    assert mcid not in found, ('Duplicate page MCID', index, mcid)
                    found.add(mcid)
                stack.append(mcid)
            elif operator == b'EMC':
                assert stack, ('Unbalanced marked content', index)
                stack.pop()
            elif operator in (b'Tj', b'TJ', b"'", b'"'):
                values = operands[0] if operator == b'TJ' else operands[-1:]
                # Operands contain font codes, not decoded text. For example,
                # a CID ending in 0x1c can be the visible letter "a".
                if any(isinstance(value, (str, bytes)) and len(value) for value in values):
                    text.update(mcid for mcid in stack if mcid is not None)
        assert not stack, ('Unclosed marked content', index)
        mcids[index] = found
        text_mcids[index] = text

    def link_content(node, inherited_page=None):
        page = node.get('/Pg', inherited_page)
        marked = []
        objects = []
        for item in children(node.get('/K')):
            item = item.get_object()
            if isinstance(item, int):
                marked.append((node, page, int(item)))
            elif isinstance(item, dict):
                kind = item.get('/Type')
                if kind == '/MCR':
                    assert '/Stm' not in item, 'Form-XObject link content is outside this fixture'
                    marked.append((node, item.get('/Pg', page), int(item['/MCID'])))
                elif kind == '/OBJR':
                    objects.append((item, item.get('/Pg', page)))
                elif kind == '/StructElem':
                    sub_marked, sub_objects = link_content(item, page)
                    marked.extend(sub_marked)
                    objects.extend(sub_objects)
        return marked, objects

    linked = set()
    annotation_count = destination_count = marked_count = 0
    struct_parent_keys = set()
    destination_targets = {}
    for page_index, page in enumerate(reader.pages):
        for reference in page.get('/Annots', []):
            annotation = reference.get_object()
            if annotation.get('/Subtype') != '/Link':
                continue
            assert '/StructParent' in annotation, ('Untagged link annotation', page_index)
            key = int(annotation['/StructParent'])
            assert key not in struct_parent_keys, ('Reused annotation StructParent', key)
            struct_parent_keys.add(key)
            assert key in parents, ('Missing annotation ParentTree entry', key)
            link_reference = parents[key]
            link = link_reference.get_object()
            link_key = object_key(link_reference)
            assert link_key in elements, ('Link structure is detached from the tree', key)
            assert role(link) == '/Link', ('Annotation owner is not a Link', key)
            linked.add(link_key)
            marked, objects = link_content(link)
            matching = [(obj, owner_page) for obj, owner_page in objects
                        if object_key(obj.get('/Obj')) == object_key(reference)]
            assert len(matching) == 1, ('Missing/duplicate annotation OBJR', key)
            assert object_key(matching[0][1]) == object_key(page), ('OBJR page mismatch', key)
            assert marked, ('Link has no marked text content', key)
            assert any(object_key(owner_page) == object_key(page) for _, owner_page, _ in marked), \
                ('Link has no text on annotation page', key)
            has_text = False
            for owner, owner_page, mcid in marked:
                assert object_key(owner_page) in pages, ('MCR page is absent', key)
                index = pages[object_key(owner_page)]
                assert mcid in mcids[index], ('MCR missing from page content', key, mcid)
                has_text |= mcid in text_mcids[index]
                source_page = reader.pages[index]
                assert '/StructParents' in source_page, ('Page has no StructParents', index)
                page_key = int(source_page['/StructParents'])
                assert page_key in parents, ('Missing page ParentTree entry', index)
                owners = parents[page_key].get_object()
                assert 0 <= mcid < len(owners), ('MCID missing from ParentTree array', key, mcid)
                assert object_key(owners[mcid]) == object_key(owner), ('Wrong MCID owner', key, mcid)
                marked_count += 1
            assert has_text, ('Link has only empty marked content', key)
            action = annotation.get('/A', {})
            if action.get('/S') == '/GoTo':
                assert action.get('/D') in reader.named_destinations, ('Invalid named destination', key)
                assert '/SD' in action, ('Missing structural destination', key)
                destination = action['/SD']
                assert isinstance(destination, list) and len(destination) >= 2, \
                    ('Invalid structural destination array', key)
                target = object_key(destination[0])
                assert target in elements, ('Detached structural destination', key)
                name = action['/D']
                if name in destination_targets:
                    assert destination_targets[name] == target, ('Inconsistent structural destination', name)
                destination_targets[name] = target
                destination_count += 1
            annotation_count += 1

    all_link_elements = {key for key, node in elements.items() if role(node) == '/Link'}
    assert linked == all_link_elements, ('Orphaned Link elements', all_link_elements - linked)
    assert annotation_count, 'Tagged test fixture has no links'
    return dict(annotations=annotation_count, link_elements=len(linked),
                structural_destinations=destination_count, marked_content_checks=marked_count)


def check_rejections(reader):
    """Ensure the inspector rejects broken associations in a real compiled file."""
    page, reference = next((page, reference) for page in reader.pages
                           for reference in page.get('/Annots', [])
                           if reference.get_object().get('/Subtype') == '/Link')
    annotation = reference.get_object()
    tree = reader.trailer['/Root']['/StructTreeRoot']
    link = number_tree(tree['/ParentTree'])[int(annotation['/StructParent'])].get_object()
    objr = next(item.get_object() for item in children(link['/K'])
                if isinstance(item.get_object(), dict) and item.get_object().get('/Type') == '/OBJR')
    mcr = next(item.get_object() for item in children(link['/K'])
               if isinstance(item.get_object(), dict) and item.get_object().get('/Type') == '/MCR')
    mutations = (
        (annotation, '/StructParent', None, 'Untagged link annotation'),
        (link, '/S', NameObject('/Span'), 'Annotation owner is not a Link'),
        (objr, '/Obj', page.indirect_reference, 'Missing/duplicate annotation OBJR'),
        (mcr, '/MCID', NumberObject(2147483647), 'MCR missing from page content'),
        (annotation['/A'], '/SD', ArrayObject([page.indirect_reference, NameObject('/Fit')]),
         'Detached structural destination'),
    )
    for node, field, replacement, diagnostic in mutations:
        previous = node.raw_get(field)
        try:
            if replacement is None:
                del node[field]
            else:
                node[NameObject(field)] = replacement
            try:
                inspect_links(reader)
            except AssertionError as error:
                assert diagnostic in str(error), ('Unexpected corruption diagnostic', diagnostic, str(error))
            else:
                raise AssertionError(('Broken association was accepted', diagnostic))
        finally:
            node[NameObject(field)] = previous
    return len(mutations)
