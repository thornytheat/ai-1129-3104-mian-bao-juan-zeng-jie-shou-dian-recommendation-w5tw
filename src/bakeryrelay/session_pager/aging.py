from collections import Counter

from ..box_yield.service import REPEAT_COST

# 续页排序 = 当页业务得分 + 等待老化 − 同源惩罚。
# 每多等一页加 AGING_STEP，至多累积 AGING_CAP 页。
# 业务得分与同源惩罚的最大落差为 1 + 2*REPEAT_COST = 1.12，
# 等待 AGING_CAP 页后老化加成达到 1.2，必然盖过任何刚放行的新候选，
# 因此新候选可以凭当页份数先收几箱，但旧候选不会一直被插队。
AGING_STEP = 0.05
AGING_CAP = 24


def aging_bonus(waited_pages):
    return AGING_STEP * min(max(int(waited_pages), 0), AGING_CAP)


def rank_pending(plans, entered, page, group_counts):
    """排出本页待发候选，兼顾当页能收的份数和旧候选的等待时间。

    `plans` 为当前仍放行的 DeliveryPlan（得分已按最新名录重算）；
    `entered` 记录各候选进入待发名单时的页号，新放行候选记为当前页；
    `group_counts` 为本次检索已发出站点的同源计数，跨页延续不重复清零。
    逐项产出 (plan, waited_pages, rate)，按续页优先级递减。
    """
    waiting = {plan.key: plan for plan in plans}
    seen = Counter(group_counts)
    while waiting:
        rates = {}
        for key, plan in waiting.items():
            waited = page - entered.get(key, page)
            rates[key] = plan.original_score + aging_bonus(waited) - REPEAT_COST * min(seen[plan.group], 2)
        pick = min(rates, key=lambda key: (-rates[key], -waiting[key].utility, key))
        choice = waiting.pop(pick)
        yield choice, page - entered.get(pick, page), rates[pick]
        seen[choice.group] += 1
