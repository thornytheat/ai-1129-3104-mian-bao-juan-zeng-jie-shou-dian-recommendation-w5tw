from dataclasses import dataclass

from .surplus_descriptor.service import parse,describe_request
from .receiver_register.service import snapshot,snapshot_receipt
from .catchment_recall.service import retrieve
from .handover_clearance.service import assess,review_matrix
from .box_yield.service import select,shortlist_tradeoffs,text_baseline
from .donation_account.service import trace,evaluate_results
from .settings import case_records,source_records


@dataclass(frozen=True)
class ReplaySession:
    request: object
    view: object
    recall: object
    eligibility: object
    selection: object

    def receipt(self):
        delivery=self.selection.as_receipt()
        delivery.update(audit=trace(self.request,self.view,self.recall,self.eligibility,self.selection),
                        rejections=[row.as_receipt() for row in self.eligibility.rejected],
                        review_by_dimension=review_matrix(self.eligibility),tradeoffs=shortlist_tradeoffs(self.selection),
                        baseline=text_baseline(self.eligibility,self.recall,self.request.top_k))
        return delivery

    def stage(self, label):
        match label:
            case 'request':
                return describe_request(self.request)
            case 'snapshot':
                return snapshot_receipt(self.view)
            case 'recall':
                return self.recall.as_receipt()
            case 'eligibility':
                return self.eligibility.as_receipt()
            case 'ranking':
                return self.selection.as_receipt()
            case 'audit':
                return self.receipt()
        raise KeyError(label)


def run_search(document,history):
    query=parse(document)
    at=snapshot(history,query.as_of)
    suggested=retrieve(query,at)
    checked=assess(query,at,suggested)
    ruling=select(query,checked)
    return ReplaySession(query,at,suggested,checked,ruling)


def replay(documents,events,cutoff=5):
    if len(documents)>60 or cutoff not in range(1,31):
        raise ValueError('回放规模超出工作单限制')
    archive={}
    for doc in documents:
        tryout=doc['request']|{'top_k':cutoff}
        archive[doc['key']]=run_search(tryout,events).receipt()
    comparison=evaluate_results(archive,documents,cutoff)
    return comparison|dict(cutoff=cutoff,funnel_by_case={key:answer['audit']['counts'] for key,answer in archive.items()})


def sample_case(key):
    library={item['key']:item for item in case_records()}
    return library[key]


def sample_run(key):
    standard=sample_case(key)['request']
    return run_search(standard,source_records())
