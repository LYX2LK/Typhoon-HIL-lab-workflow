"""Read-only commands over the bundled engineering tables."""


def register(sub):
    actions = sub.add_parser('knowledge').add_subparsers(dest='action', required=True)
    actions.add_parser('validate')
    for action in ('retrieve', 'snapshot', 'trace-test', 'trace-diagnosis'):
        parser = actions.add_parser(action)
        parser.add_argument('--object-id', required=True)
        parser.add_argument('--object-version', required=True)
        parser.add_argument('--conditions', nargs='+', default=[])
        if action in ('retrieve', 'snapshot'):
            parser.add_argument('--task', choices=['test', 'diagnosis'], required=action == 'snapshot')
        if action == 'retrieve':
            parser.add_argument('--query', required=True)
            parser.add_argument('--limit', type=int, default=10)
            parser.add_argument('--audit', action='store_true')
        if action.startswith('trace-'):
            parser.add_argument('--hops', type=int, default=8)
        if action == 'trace-test':
            parser.add_argument('--events', nargs='+', required=True)
            parser.add_argument('--target', default='recovery_ms')
        if action == 'trace-diagnosis':
            parser.add_argument('--symptom', required=True)
            parser.add_argument('--available-observations', nargs='+', default=[])


def dispatch(args):
    from .knowledge import TABLES, load, retrieve, snapshot
    from .knowledge_paths import trace_diagnosis, trace_test

    doc = load()
    if args.action == 'validate':
        return dict(counts={table: len(doc[table]) for table in TABLES}, objects=doc['objects'])
    functions = {'retrieve': retrieve, 'snapshot': snapshot,
                 'trace-test': trace_test, 'trace-diagnosis': trace_diagnosis}
    options = {k: v for k, v in vars(args).items() if k not in ('command', 'action')}
    return functions[args.action](doc, **options)
