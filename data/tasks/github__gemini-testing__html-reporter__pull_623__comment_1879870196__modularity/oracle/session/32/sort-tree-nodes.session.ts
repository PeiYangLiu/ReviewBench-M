import {expect} from 'chai';

import {EntityType, TreeNode} from 'lib/static/new-ui/features/suites/components/SuitesPage/types';
import {sortTreeNodes} from 'lib/static/new-ui/features/suites/components/SuitesTreeView/utils';
import {SortDirection, SortType, TreeViewMode} from 'lib/static/new-ui/types/store';

const result = (id: string, parentId: string, timestamp: number, duration: number) => ({
    id,
    parentId,
    timestamp,
    duration,
    attempt: 0,
    imageIds: [],
    status: 'success',
    metaInfo: {},
    suitePath: [],
    name: parentId
});

const browserNode = (id: string, title: string): TreeNode => ({
    data: {
        id,
        entityId: id,
        entityType: EntityType.Browser,
        title: [title],
        status: null,
        tags: []
    }
});

const context = (sortType: SortType, direction = SortDirection.Asc) => ({
    browsers: {
        alpha: {id: 'alpha', name: 'Alpha', parentId: 'suite', resultIds: ['a1', 'a2']},
        beta: {id: 'beta', name: 'Beta', parentId: 'suite', resultIds: ['b1']}
    },
    browsersState: {
        alpha: {shouldBeShown: true},
        beta: {shouldBeShown: true}
    },
    results: {
        a1: result('a1', 'alpha', 200, 1000),
        a2: result('a2', 'alpha', 250, 3000),
        b1: result('b1', 'beta', 100, 500)
    },
    images: {},
    suites: {},
    groups: {},
    treeViewMode: TreeViewMode.List,
    currentSortDirection: direction,
    currentSortExpression: {id: 'session-sort', label: 'Session sort', type: sortType}
}) as any;

describe('sortTreeNodes public behavior', () => {
    it('sorts browser nodes by aggregate duration and exposes duration tags', () => {
        const nodes = [browserNode('alpha', 'Alpha'), browserNode('beta', 'Beta')];
        const sorted = sortTreeNodes(context(SortType.ByDuration), nodes);

        expect(sorted.map(node => node.data.id)).to.deep.equal(['beta', 'alpha']);
        expect(sorted[0].data.tags).to.deep.equal(['1 run', '0.5s in total']);
        expect(sorted[1].data.tags).to.deep.equal(['2 runs', '4s in total, 2s on avg.']);
        expect(nodes.map(node => node.data.id)).to.deep.equal(['alpha', 'beta']);
    });

    it('sorts by first-run start time in either direction', () => {
        const ascending = sortTreeNodes(
            context(SortType.ByStartTime),
            [browserNode('alpha', 'Alpha'), browserNode('beta', 'Beta')]
        );
        const descending = sortTreeNodes(
            context(SortType.ByStartTime, SortDirection.Desc),
            [browserNode('alpha', 'Alpha'), browserNode('beta', 'Beta')]
        );

        expect(ascending.map(node => node.data.id)).to.deep.equal(['beta', 'alpha']);
        expect(descending.map(node => node.data.id)).to.deep.equal(['alpha', 'beta']);
        expect(ascending[0].data.tags[0]).to.match(/^Started at \d{2}:\d{2}:\d{2}$/);
    });
});
