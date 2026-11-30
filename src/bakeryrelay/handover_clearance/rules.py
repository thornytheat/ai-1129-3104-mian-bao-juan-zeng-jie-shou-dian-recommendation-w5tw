def screen(receiver, request, context):
    problems = []
    if len(context['accepted_goods'])!=len(set(request['goods'])) or not request['goods']:
        problems.append('品类接收范围不全')
    if context['declined_allergens']:
        problems.append('过敏原接收限制')
    if context['handoff_minute']>=receiver['closes']:
        problems.append('收货窗口不足')
    if context['remaining_minutes']<receiver['hold']:
        problems.append('剩余保质时间不足')
    if context['fit_boxes']==0:
        problems.append('不足一整箱')
    return problems


def collection_requirements(receiver, surplus_lot, context):
    return {'missing_hold_minutes':max(0,receiver['hold']-context['remaining_minutes']),
            'late_handoff_minutes':max(0,context['handoff_minute']-receiver['closes']+1),
            'remaining_shelf_units':receiver['max_units']-context['fit_boxes']*surplus_lot['units'],
            'unaccepted_products':sorted(set(surplus_lot['goods'])-set(context['accepted_goods']))}
