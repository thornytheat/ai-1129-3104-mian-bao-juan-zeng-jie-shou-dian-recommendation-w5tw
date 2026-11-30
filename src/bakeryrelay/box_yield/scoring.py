from math import ceil


def utility(receiver, request, context):
    boxes = context['fit_boxes']
    total = max(1,request['boxes'])
    accepted = boxes*request['units']
    cost_per_box = (receiver['distance']+ceil(receiver['travel']/15))/max(1,boxes)
    return .76*boxes/total+.24/(1+cost_per_box), {'assigned_servings':accepted,'unassigned_boxes':total-boxes,'route_km':receiver['distance']}


def postprocess(ranked, request):
    remaining=request['boxes']
    stops=[]
    occupied=set()
    for receiver in ranked:
        if remaining==0:
            break
        if receiver.group in occupied:
            continue
        take=min(remaining,receiver.evidence['fit_boxes'])
        if take:
            stops.append({'receiver':receiver.key,'boxes':take,'servings':take*request['units'],
                          'handoff_minute':receiver.evidence['handoff_minute']})
            remaining-=take
            occupied.add(receiver.group)
    return {'handoff_plan':stops,'unassigned_boxes':remaining,'confirmed_servings':(request['boxes']-remaining)*request['units'],
            'conservation_ok':sum(x['boxes'] for x in stops)+remaining==request['boxes']}
